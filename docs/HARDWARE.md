# Hardware guide

Everything needed to go from loose parts to audio streaming into HarmonyHub.

![Hardware](../assets/hardware.png)

## Parts

| Part | Notes |
|------|-------|
| ESP32 DevKit (ESP-WROOM-32, 30 or 38 pin) | Any board with a CP2102 or CH340 USB chip works |
| INMP441 I2S MEMS microphone | The round breakout with 6 pins |
| SSD1306 OLED 128x64, I2C (optional) | 0.96", 4 pins: GND VCC SCL SDA |
| Breadboard + jumper wires | Keep the mic wires short (< 15 cm) |
| Micro-USB **data** cable | Charge-only cables are the #1 reason "nothing shows up" |

## Wiring

### INMP441 microphone → ESP32

| INMP441 pin | ESP32 pin | What it is |
|-------------|-----------|------------|
| VDD | **3V3** | Power. Never 5 V/VIN, it will damage the mic |
| GND | GND | Ground |
| SCK | **GPIO 14** | I2S bit clock |
| WS  | **GPIO 15** | I2S word select (left/right clock) |
| SD  | **GPIO 32** | I2S data out of the mic |
| L/R | GND | Picks the mic's I2S slot. The firmware reads both slots and follows the one with sound, so a loose L/R still works |

### SSD1306 OLED → ESP32 (optional)

| OLED pin | ESP32 pin |
|----------|-----------|
| VCC | 3V3 |
| GND | GND |
| SDA | **GPIO 21** |
| SCL | **GPIO 22** |

```
              ┌──────────────────────┐
              │        ESP32         │
  INMP441     │                      │      OLED
  VDD  ───────┤ 3V3            3V3   ├─────── VCC
  GND  ───────┤ GND            GND   ├─────── GND
  SCK  ───────┤ GPIO14      GPIO21   ├─────── SDA
  WS   ───────┤ GPIO15      GPIO22   ├─────── SCL
  SD   ───────┤ GPIO32               │
  L/R  ───────┤ GND                  │
              │        [USB]         │
              └──────────┬───────────┘
                         └── to PC
```

Tip: plug both 3V3 lines into the breadboard's red rail and both GNDs into the blue rail, then run one wire from each rail to the ESP32.

## Flashing the firmware

The sketch is in `firmware/harmony_hub_firmware/harmony_hub_firmware.ino`.

1. Install **Arduino IDE 2**.
2. *File → Preferences → Additional boards manager URLs*, add
   `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json`
3. *Tools → Board → Boards Manager*, install **esp32 by Espressif Systems**.
   Version **2.0.17** is the one this was built against. 3.x also compiles, with deprecation warnings for the I2S driver.
4. *Tools → Manage Libraries*, install **Adafruit SSD1306** and **Adafruit GFX Library** (say yes to the dependencies).
5. Open the sketch, then pick:
   - Board: **ESP32 Dev Module**
   - Upload speed: 921600
   - Port: `/dev/ttyUSB0` (Linux), `COMx` (Windows) or `/dev/cu.usbserial-*` (macOS)
6. Upload. If it hangs on `Connecting.....`, hold the **BOOT** button until the upload starts.

After the upload the OLED shows *HarmonyHub fw 2.0.2* and then *Waiting for app*.

> Close the Arduino Serial Monitor before starting HarmonyHub. Only one program can hold the port at a time, and the stream is binary, so the monitor only shows gibberish anyway.

## Linux setup (once)

```bash
# allow your user to open serial ports, then log out and back in
sudo usermod -aG dialout $USER

# Fedora / some distros: brltty grabs CH340 boards as braille displays
sudo dnf remove brltty        # or: sudo apt remove brltty
```

## First run

```bash
./run.sh            # auto-detects the ESP32
./run.sh --demo     # no hardware: built-in demo signal
```

Open **Settings → Connection details**. When everything is right it shows:

- State: `Streaming`
- Protocol: `binary frames (v2 firmware)`
- Firmware: `HELLO HarmonyHub fw=2.0.2 sr=8000 mic=INMP441 oled=yes`

The OLED switches from *Waiting for app* to the live note/sound view and follows the page you're on: the tuner needle on the Tuner page, the matched song title on Song ID.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| *Searching for ESP32* forever | Data cable? `ls /dev/ttyUSB* /dev/ttyACM*` should list it. Remove brltty (see above). |
| *Permission denied* | `sudo usermod -aG dialout $USER`, then log out and back in |
| *Port busy* | Close the Arduino Serial Monitor / other serial apps |
| *Port open, waiting for audio* | Wrong baud, or old firmware. Press **EN** on the board; re-flash. |
| Protocol says *text lines* | Old firmware is still on the board. Flash the v2 sketch for lower latency. |
| Connected, but the waveform is flat | Open **Settings → Connection details** and look at *Mic (raw I2S)*. A peak of 0–1 means the mic sends nothing: check VDD→3V3 (not 5V), SCK→GPIO14 / WS→GPIO15 (easy to swap), SD→GPIO32, and reseat the module in the breadboard. |
| Signal is very quiet | Raise `GAIN` at the top of the sketch (4 → 8) and re-flash |
| Signal clips constantly | Lower `GAIN` (4 → 2) |
| OLED blank | Check SDA/SCL aren't swapped. Some modules use address 0x3D; the firmware tries both. |
| Song ID never matches | Add the song to the library first (Import file or Record), then play it near the mic |

## Serial protocol (for hacking)

ESP32 → PC, 921600 baud, binary frames:

```
0xA5 0x5A | type (1) | length (2, little endian) | payload | checksum (1 = sum of payload & 0xFF)

type 0x01  audio  int16 little-endian samples, 8000 Hz mono, 128 per frame (16 ms)
type 0x02  info   ASCII, e.g. "HELLO HarmonyHub fw=2.0.2 sr=8000 mic=INMP441 oled=yes"
                  and once a second "STAT raw_peak=<n> slot=A|B a=<n> b=<n>"
                  (loudest 24-bit mic word per I2S slot; 0 means that slot is silent)
```

PC → ESP32, newline-terminated text:

| Command | Effect |
|---------|--------|
| `HELLO?` | Board answers with an info frame |
| `STATUS:CONNECTED` / `STATUS:NOT_CONNECTED` | Online indicator |
| `MODE:LIVE` / `MODE:TUNER` / `MODE:SONGID` | Switches the OLED view |
| `NOTE:A4` | Current note |
| `CENTS:-12` | Tuner needle position |
| `CLASS:Speech` | Sound class |
| `VU:0..100` | Level meter (sent 10x per second, also acts as a heartbeat) |
| `REC:ON` / `REC:OFF` | Recording dot |
| `SONGID:SEARCHING` / `SONGID:MATCH:<title>` / `SONGID:NOMATCH` | Song ID result |

The app still understands old firmware that prints one number per line. It detects this automatically.
