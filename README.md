# HarmonyHub

A real-time audio analysis desktop app built with an ESP32, an INMP441 microphone and Python.

The goal was simple: build something that ties together embedded systems, digital signal processing and desktop software in one project that feels like a real tool.
HarmonyHub streams live audio from an ESP32, visualizes it in real time, detects musical notes, tunes instruments, records audio and identifies songs with local audio fingerprinting. The OLED on the board mirrors what the app hears.

![Live Workspace](assets/live.png)

## Features

- **Live workspace**: waveform, log-frequency spectrum with peak hold, scrolling waterfall spectrogram, note, level, noise floor, latency and CPU readouts
- **Instrument tuner**: YIN pitch detection accurate to about ±2 cents (75 Hz – 1.2 kHz), spring-damped needle, presets for guitar, drop D, bass, ukulele and violin, adjustable A4, tuning history
- **Song identifier**: Shazam-style landmark fingerprinting that runs fully offline. Import songs from WAV/FLAC/MP3/OGG or record them from the mic.
- **Recorder**: one-click WAV recording, a recordings browser with waveform preview, playback, rename, delete, and "add to song library"
- **Sound classifier**: silence / speech / music / clap / drums from hand-built DSP features
- **Noise reduction**: spectral subtraction that learns the room's background noise
- **OLED companion display**: note, tuner needle, sound class, VU meter, song match and recording indicator, driven by the app
- **Robust connection**: auto-detects the board, reconnects when it's unplugged and replugged, live connection diagnostics
- **Demo mode**: try everything without hardware (`./run.sh --demo`)
- Settings persist between runs. Session logs go to CSV.

## Hardware

| Part | |
|------|-|
| ESP32 DevKit | ESP-WROOM-32 |
| INMP441 | I2S MEMS microphone |
| SSD1306 OLED | 128x64 I2C, optional |

```
INMP441  VDD→3V3  GND→GND  SCK→GPIO14  WS→GPIO15  SD→GPIO32  L/R→GND
OLED     VCC→3V3  GND→GND  SDA→GPIO21  SCL→GPIO22
```

Full wiring, flashing steps and troubleshooting: **[docs/HARDWARE.md](docs/HARDWARE.md)**

## Quick start

```bash
git clone https://github.com/thakurAarusH/HarmonyHub.git
cd HarmonyHub

./run.sh            # creates .venv, installs requirements, auto-detects the ESP32
./run.sh --demo     # no hardware needed
```

Or by hand:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py [--port /dev/ttyUSB0] [--demo]
```

Flash `firmware/harmony_hub_firmware/harmony_hub_firmware.ino` to the ESP32 first (Arduino IDE, esp32 core 2.0.x, Adafruit SSD1306 + GFX libraries).

## How it works

```
  INMP441 ──I2S 16 kHz──▶ ESP32 ──USB 921600, binary frames──▶ HarmonyHub
                          │                                     │
                          ├ DC block                            ├ serial thread: frame parser, reconnect
                          ├ anti-alias FIR, ÷2 → 8 kHz          ├ DSP: noise reduction, YIN pitch, classifier
                          └ OLED on core 0                      ├ GUI: waveform · spectrum · waterfall · tuner
                                    ▲                           └ song ID worker: landmark fingerprints
                                    └──── NOTE / CENTS / MODE / VU / SONGID commands ────┘
```

Each 128-sample chunk (16 ms) is processed on the serial thread in well under a millisecond. Only results are handed to the GUI thread, and the graphs pull data on their own frame tick, only while they're visible. End-to-end latency from mic to screen is about 20 ms.

## Screenshots

| Tuner | Song identifier |
|-------|-----------------|
| ![Tuner](assets/tuner.png) | ![Song ID](assets/songid.png) |

| Recordings |
|------------|
| ![Recordings](assets/recordings.png) |

## Project structure

```
HarmonyHub
├── app
│   ├── core          # pure Python: serial protocol, DSP, fingerprinting, recorder (no Qt)
│   ├── workers       # Qt wrappers: audio engine, song identifier
│   ├── ui            # main window, pages, graphs, widgets, theme
│   ├── config.py     # every constant in one place
│   └── state.py      # app-wide state + settings shared by all pages
├── firmware          # ESP32 Arduino sketch
├── docs              # hardware guide
├── assets            # screenshots
├── main.py
├── run.sh
└── requirements.txt
```

Recordings, the song library and session logs are written to `recordings/` and `logs/` and are not tracked by git.

## Roadmap

- [x] Live waveform, spectrum, waterfall
- [x] Instrument tuner with presets
- [x] Recording + recordings browser
- [x] Local song identification with file import
- [x] OLED companion display
- [x] Binary low-latency serial protocol
- [ ] Beat / BPM detection
- [ ] Chord detection
- [ ] ML-based sound classification
- [ ] Wi-Fi streaming (no USB cable)

## What I learned

- Digital signal processing: FFTs, spectrograms, FIR filters, decimation
- YIN pitch detection
- Audio fingerprinting
- Serial protocol design and framing
- Embedded systems and FreeRTOS tasks on the ESP32
- Multithreaded desktop applications
- PyQt5 application development

If you find a bug or have an idea that could make HarmonyHub better, feel free to open an issue or submit a pull request.

— AarusH Thakur

## License

MIT, see [LICENSE](LICENSE).
