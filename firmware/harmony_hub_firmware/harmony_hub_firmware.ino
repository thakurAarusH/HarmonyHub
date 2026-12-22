/*
  HARMONY HUB firmware v2.0.0
  ===========================
  Board:   ESP32 Dev Module (Arduino-ESP32 core 2.0.x recommended, 3.x also builds)
  Libs:    Adafruit SSD1306, Adafruit GFX Library

  What it does
    - Reads the INMP441 over I2S at 16 kHz
    - DC blocking + anti-alias FIR, decimates to 8 kHz
    - Streams audio to the PC as small binary frames (low latency, low CPU)
    - Shows note / tuner needle / sound class / song match / VU on the OLED
    - OLED runs on core 0, audio on core 1, so the screen never stalls audio

  WIRING (see docs/HARDWARE.md)
    INMP441:  VDD->3V3  GND->GND  SCK->GPIO14  WS->GPIO15  SD->GPIO32  L/R->GND
    OLED:     VCC->3V3  GND->GND  SDA->GPIO21  SCL->GPIO22

  SERIAL: 921600 baud

  ESP32 -> PC  frame:  0xA5 0x5A | type | len_lo len_hi | payload | sum(payload) & 0xFF
                type 0x01 = audio, int16 little endian, 8000 Hz mono
                type 0x02 = info text ("HELLO ...")
  PC -> ESP32  lines:  HELLO?  NOTE:A4  CENTS:-12  CLASS:Speech  STATUS:CONNECTED
                       REC:ON  MODE:TUNER  SONGID:MATCH:Title  VU:0..100
*/

#include <driver/i2s.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define FW_VERSION "2.0.2"

// ── Pins ───────────────────────────────────────────────────────
#define I2S_WS    15
#define I2S_SD    32
#define I2S_SCK   14
#define I2S_PORT  I2S_NUM_0
#define OLED_SDA  21
#define OLED_SCL  22

// ── Audio ──────────────────────────────────────────────────────
#define I2S_RATE      16000
#define OUT_RATE      8000
#define I2S_BLOCK     256                 // 16 ms per block at 16 kHz
#define OUT_BLOCK     (I2S_BLOCK / 2)     // 128 samples per frame
#define GAIN          4.0f                // INMP441 is quiet; raise if levels look low

#define FRAME_AUDIO   0x01
#define FRAME_INFO    0x02

// 23-tap low-pass, cutoff ~3.6 kHz at 16 kHz (scipy.signal.firwin(23, 0.45))
static const float FIR[] = {
  0.0003613f, 0.0031325f, 0.0008447f, -0.0090148f, -0.0071867f, 0.0203210f,
  0.0271940f, -0.0341193f, -0.0793501f, 0.0454874f, 0.3078372f, 0.4489854f,
  0.3078372f, 0.0454874f, -0.0793501f, -0.0341193f, 0.0271940f, 0.0203210f,
  -0.0071867f, -0.0090148f, 0.0008447f, 0.0031325f, 0.0003613f
};
#define FIR_LEN (sizeof(FIR) / sizeof(FIR[0]))

int32_t i2sBuffer[I2S_BLOCK * 2];        // both I2S slots, interleaved
float   history[FIR_LEN + I2S_BLOCK];     // filter history + current block
float   dcX1 = 0, dcY1 = 0;
uint8_t frameBuf[5 + OUT_BLOCK * 2 + 1];

// ── OLED ───────────────────────────────────────────────────────
#define SCREEN_W 128
#define SCREEN_H 64
Adafruit_SSD1306 display(SCREEN_W, SCREEN_H, &Wire, -1);
bool oledOk = false;

// ── Shared state (written by loop() on core 1, read by the OLED task on core 0)
portMUX_TYPE stateMux = portMUX_INITIALIZER_UNLOCKED;
struct UiState {
  char note[8];
  char cls[16];
  char mode[10];
  char song[42];
  int  cents;
  int  vu;
  bool recording;
  uint32_t lastCmdMs;
} ui = {"--", "Listening", "LIVE", "", 0, 0, false, 0};

#define WAVE_W 64
volatile int8_t waveDisp[WAVE_W];
volatile uint8_t waveIdx = 0;

int32_t  rawPeak = 0;                    // loudest word in the slot we use
int32_t  peakA = 0, peakB = 0;           // per-slot peaks, reported in STAT
float    energyA = 0, energyB = 0;       // slow per-slot loudness, picks the mic's slot
uint8_t  micSlot = 0;                    // 0 = first word of each pair, 1 = second
uint32_t lastStatMs = 0;

char cmdBuf[64];
uint8_t cmdLen = 0;

// ─────────────────────────────────────────────────────────────────
//  I2S
// ─────────────────────────────────────────────────────────────────
void i2sSetup() {
  const i2s_config_t cfg = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
    .sample_rate = I2S_RATE,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
    .channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT,   // read both slots; L/R wiring varies
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags = 0,
    .dma_buf_count = 6,
    .dma_buf_len = I2S_BLOCK,
    .use_apll = false,
    .tx_desc_auto_clear = false,
    .fixed_mclk = 0
  };
  const i2s_pin_config_t pins = {
    .bck_io_num   = I2S_SCK,
    .ws_io_num    = I2S_WS,
    .data_out_num = I2S_PIN_NO_CHANGE,
    .data_in_num  = I2S_SD
  };
  i2s_driver_install(I2S_PORT, &cfg, 0, NULL);
  i2s_set_pin(I2S_PORT, &pins);
  i2s_start(I2S_PORT);
}

// ─────────────────────────────────────────────────────────────────
//  Framing
// ─────────────────────────────────────────────────────────────────
void sendFrame(uint8_t type, const uint8_t *payload, uint16_t len) {
  uint8_t header[5] = {0xA5, 0x5A, type, (uint8_t)(len & 0xFF), (uint8_t)(len >> 8)};
  uint8_t sum = 0;
  for (uint16_t i = 0; i < len; i++) sum += payload[i];
  Serial.write(header, 5);
  Serial.write(payload, len);
  Serial.write(&sum, 1);
}

void sendHello() {
  char msg[96];
  snprintf(msg, sizeof(msg), "HELLO HarmonyHub fw=%s sr=%d mic=INMP441 oled=%s",
           FW_VERSION, OUT_RATE, oledOk ? "yes" : "no");
  sendFrame(FRAME_INFO, (const uint8_t *)msg, strlen(msg));
}

// ─────────────────────────────────────────────────────────────────
//  Commands from the PC
// ─────────────────────────────────────────────────────────────────
void copyField(char *dst, size_t dstSize, const char *src) {
  strncpy(dst, src, dstSize - 1);
  dst[dstSize - 1] = '\0';
}

void handleCommand(char *c) {
  if (strcmp(c, "HELLO?") == 0) { sendHello(); return; }

  portENTER_CRITICAL(&stateMux);
  ui.lastCmdMs = millis();
  if      (!strncmp(c, "NOTE:", 5))   copyField(ui.note, sizeof(ui.note), c + 5);
  else if (!strncmp(c, "CENTS:", 6))  ui.cents = atoi(c + 6);
  else if (!strncmp(c, "CLASS:", 6))  copyField(ui.cls, sizeof(ui.cls), c + 6);
  else if (!strncmp(c, "MODE:", 5))   copyField(ui.mode, sizeof(ui.mode), c + 5);
  else if (!strncmp(c, "VU:", 3))     ui.vu = atoi(c + 3);
  else if (!strcmp(c, "REC:ON"))      ui.recording = true;
  else if (!strcmp(c, "REC:OFF"))     ui.recording = false;
  else if (!strcmp(c, "STATUS:NOT_CONNECTED")) ui.lastCmdMs = 0;
  else if (!strncmp(c, "SONGID:MATCH:", 13)) copyField(ui.song, sizeof(ui.song), c + 13);
  else if (!strcmp(c, "SONGID:SEARCHING"))   copyField(ui.song, sizeof(ui.song), "Searching...");
  else if (!strcmp(c, "SONGID:NOMATCH"))     copyField(ui.song, sizeof(ui.song), "No match");
  else if (!strcmp(c, "SONGID:IDLE"))        ui.song[0] = '\0';
  portEXIT_CRITICAL(&stateMux);
}

void readCommands() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (cmdLen) {
        cmdBuf[cmdLen] = '\0';
        handleCommand(cmdBuf);
        cmdLen = 0;
      }
    } else if (cmdLen < sizeof(cmdBuf) - 1) {
      cmdBuf[cmdLen++] = ch;
    } else {
      cmdLen = 0;   // overlong garbage, drop it
    }
  }
}

// ─────────────────────────────────────────────────────────────────
//  OLED (runs as its own task on core 0)
// ─────────────────────────────────────────────────────────────────
void drawCentered(const char *s, int y, int size) {
  display.setTextSize(size);
  int w = strlen(s) * 6 * size;
  display.setCursor(max(0, (SCREEN_W - w) / 2), y);
  display.print(s);
}

void drawOLED(const UiState &s, bool online, uint8_t tick) {
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  // top bar
  display.fillRect(0, 0, 128, 11, SSD1306_WHITE);
  display.setTextColor(SSD1306_BLACK);
  display.setTextSize(1);
  display.setCursor(2, 2);
  display.print("HARMONY HUB");
  display.setCursor(128 - strlen(s.mode) * 6 - 2, 2);
  display.print(s.mode);
  display.setTextColor(SSD1306_WHITE);

  if (!online) {
    drawCentered("Waiting for app", 22, 1);
    drawCentered("python main.py", 36, 1);
    for (int i = 0; i < 3; i++) {
      int x = 52 + i * 10;
      if ((tick / 3) % 3 == i) display.fillCircle(x, 54, 3, SSD1306_WHITE);
      else                     display.drawCircle(x, 54, 3, SSD1306_WHITE);
    }
    display.display();
    return;
  }

  if (!strcmp(s.mode, "TUNER")) {
    drawCentered(s.note, 15, 3);
    // scale -50..+50 cents
    display.drawFastHLine(14, 50, 100, SSD1306_WHITE);
    for (int c = -50; c <= 50; c += 25) {
      int x = 64 + c;
      display.drawFastVLine(x, c == 0 ? 45 : 47, c == 0 ? 8 : 4, SSD1306_WHITE);
    }
    if (strcmp(s.note, "--")) {
      int x = 64 + constrain(s.cents, -50, 50);
      display.fillTriangle(x, 49, x - 4, 42, x + 4, 42, SSD1306_WHITE);
      char buf[12];
      if (abs(s.cents) <= 5) strcpy(buf, "IN TUNE");
      else snprintf(buf, sizeof(buf), "%+d c", s.cents);
      drawCentered(buf, 55, 1);
    }
  } else if (!strcmp(s.mode, "SONGID")) {
    display.setTextSize(1);
    display.setCursor(2, 16);
    display.print("SONG ID");
    const char *song = s.song[0] ? s.song : "Press Listen";
    display.setCursor(2, 30);
    for (int i = 0; song[i] && i < 42; i++) {
      if (i == 21) display.setCursor(2, 40);
      display.print(song[i]);
    }
  } else {   // LIVE
    display.setTextSize(1);
    display.setCursor(2, 14);
    display.print("NOTE");
    display.setCursor(68, 14);
    display.print("SOUND");
    display.drawFastVLine(63, 13, 30, SSD1306_WHITE);
    display.setTextSize(strlen(s.note) <= 2 ? 3 : 2);
    display.setCursor(4, 24);
    display.print(s.note);
    display.setTextSize(1);
    display.setCursor(68, 25);
    char cls[11];
    copyField(cls, sizeof(cls), s.cls);
    display.print(cls);
    // waveform strip
    for (uint8_t x = 0; x < WAVE_W; x++) {
      int8_t v = waveDisp[(waveIdx + x) % WAVE_W];
      display.drawFastVLine(x * 2, 50 - abs(v), abs(v) * 2 + 1, SSD1306_WHITE);
    }
  }

  // VU meter (right side of bottom bar in LIVE, full width otherwise)
  if (strcmp(s.mode, "TUNER")) {
    display.drawRect(68, 36, 58, 6, SSD1306_WHITE);
    display.fillRect(69, 37, constrain(s.vu * 56 / 100, 0, 56), 4, SSD1306_WHITE);
  }

  if (s.recording && (tick % 6) < 4) {
    display.fillCircle(122, 58, 4, SSD1306_WHITE);
  }
  display.display();
}

void oledTask(void *) {
  uint8_t tick = 0;
  for (;;) {
    UiState snap;
    portENTER_CRITICAL(&stateMux);
    snap = ui;
    portEXIT_CRITICAL(&stateMux);
    bool online = snap.lastCmdMs != 0 && (millis() - snap.lastCmdMs) < 2500;
    drawOLED(snap, online, tick++);
    vTaskDelay(pdMS_TO_TICKS(66));   // ~15 fps
  }
}

// ─────────────────────────────────────────────────────────────────
//  Setup / loop
// ─────────────────────────────────────────────────────────────────
void setup() {
  Serial.setRxBufferSize(1024);
  Serial.begin(921600);

  Wire.begin(OLED_SDA, OLED_SCL);
  Wire.setClock(400000);
  oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C) ||
           display.begin(SSD1306_SWITCHCAPVCC, 0x3D);
  if (oledOk) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    drawCentered("HarmonyHub", 20, 1);
    drawCentered("fw " FW_VERSION, 34, 1);
    display.display();
    xTaskCreatePinnedToCore(oledTask, "oled", 4096, NULL, 1, NULL, 0);
  }

  memset(history, 0, sizeof(history));
  memset((void *)waveDisp, 0, sizeof(waveDisp));
  i2sSetup();
  sendHello();
}

void loop() {
  size_t bytesRead = 0;
  i2s_read(I2S_PORT, i2sBuffer, sizeof(i2sBuffer), &bytesRead, portMAX_DELAY);
  int n = bytesRead / (2 * sizeof(int32_t));     // stereo frames

  // The INMP441 talks only in the slot its L/R pin selects and leaves the
  // other one idle, so follow whichever slot actually carries signal.
  int32_t blkA = 0, blkB = 0;
  for (int i = 0; i < n; i++) {
    int32_t a = abs(i2sBuffer[2 * i] >> 8), b = abs(i2sBuffer[2 * i + 1] >> 8);
    if (a > blkA) blkA = a;
    if (b > blkB) blkB = b;
  }
  if (blkA > peakA) peakA = blkA;
  if (blkB > peakB) peakB = blkB;
  energyA = 0.95f * energyA + 0.05f * blkA;
  energyB = 0.95f * energyB + 0.05f * blkB;
  if (micSlot == 0 && energyB > 4 * energyA + 8) micSlot = 1;
  else if (micSlot == 1 && energyA > 4 * energyB + 8) micSlot = 0;

  // 24-bit sample, left aligned in 32 bits -> float in int16 range, DC blocked
  for (int i = 0; i < n; i++) {
    int32_t word = i2sBuffer[2 * i + micSlot];
    int32_t r = abs(word >> 8);
    if (r > rawPeak) rawPeak = r;
    float x = (float)(word >> 8) / 256.0f;
    float y = x - dcX1 + 0.995f * dcY1;
    dcX1 = x;
    dcY1 = y;
    history[FIR_LEN - 1 + i] = y;
  }

  // FIR low-pass + keep every 2nd sample
  int16_t *out = (int16_t *)(frameBuf + 5);
  int outN = 0;
  int peak = 0;
  for (int i = 0; i < n && outN < OUT_BLOCK; i += 2) {
    float acc = 0;
    for (uint8_t k = 0; k < FIR_LEN; k++) acc += FIR[k] * history[i + k];
    int32_t s = (int32_t)(acc * GAIN);
    s = constrain(s, -32768, 32767);
    out[outN++] = (int16_t)s;
    if (abs(s) > peak) peak = abs(s);
  }
  memmove(history, history + n, (FIR_LEN - 1) * sizeof(float));

  // frame it up and ship it
  uint16_t len = outN * 2;
  frameBuf[0] = 0xA5; frameBuf[1] = 0x5A; frameBuf[2] = FRAME_AUDIO;
  frameBuf[3] = len & 0xFF; frameBuf[4] = len >> 8;
  uint8_t sum = 0;
  for (uint16_t i = 0; i < len; i++) sum += frameBuf[5 + i];
  frameBuf[5 + len] = sum;
  Serial.write(frameBuf, 5 + len + 1);

  // one waveform column per block for the OLED strip
  waveDisp[waveIdx] = (int8_t)constrain(peak / 2048, 0, 6);
  waveIdx = (waveIdx + 1) % WAVE_W;

  // once a second, report the loudest raw I2S word: 0 means the mic sends nothing
  if (millis() - lastStatMs >= 1000) {
    lastStatMs = millis();
    char msg[72];
    snprintf(msg, sizeof(msg), "STAT raw_peak=%ld slot=%c a=%ld b=%ld",
             (long)rawPeak, micSlot ? 'B' : 'A', (long)peakA, (long)peakB);
    sendFrame(FRAME_INFO, (const uint8_t *)msg, strlen(msg));
    rawPeak = peakA = peakB = 0;
  }

  readCommands();
}
