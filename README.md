# HarmonyHub

A real time audio analysis desktop application built using an ESP32, an INMP441 microphone and Python.

The goal was simple: to build something that combines embedded systems, digital signal processing and desktop software into one project that feels like a real tool.
HarmonyHub can stream live audio from an ESP32, visualize it in real time, detect musical notes, record audio and identify songs using local audio fingerprinting.

## Features

- Live audio streaming from ESP32
- Real time waveform visualization
- FFT spectrum analyzer
- Waterfall spectrogram
- Instrument tuner using the YIN algorithm
- Audio recording
- Local song fingerprinting
- Modern PyQt5 desktop interface

## Hardware

- ESP32 Dev Board
- INMP441 I2S MEMS Microphone
- OLED Display (optional)


## Built With

- Python
- PyQt5
- NumPy
- SciPy
- PyQtGraph
- PySerial


## How it works

```
              Sound
                │
        INMP441 Microphone
                │
              ESP32
                │
       USB Serial (921600)
                │
          HarmonyHub
                │
   ┌────────────┼────────────┐
   │            │            │
 Waveform      FFT        Pitch
                │
          Waterfall
                │
     Song Fingerprinting
                │
        Recording & UI
```


## Screenshots

### Splash Screen

![Splash](assets/splash.png)

### Live Workspace

![Live Workspace](assets/live.png)

### Instrument Tuner

![Tuner](assets/tuner.png)

### Song Identifier

![Song Identifier](assets/songid.png)


## Installation

```bash
git clone https://github.com/thakurAarusH/HarmonyHub.git

cd HarmonyHub

pip install -r requirements.txt

python main.py
```


## Project Structure

```
HarmonyHub
│
├── app
│   ├── core
│   ├── ui
│   ├── workers
│   ├── config.py
│   └── state.py
│
├── recordings
├── logs
├── assets
│
├── main.py
└── requirements.txt
```


## Roadmap

- [x] Live waveform
- [x] FFT spectrum
- [x] Waterfall spectrogram
- [x] Instrument tuner
- [x] Audio recording
- [x] Local song identification

Planned improvements:

- Online song recognition
- Beat detection
- Chord detection
- Better fingerprint database management
- AI based sound classification


## What I learned

Building HarmonyHub gave me hands-on experience with:

- Digital Signal Processing
- FFT and spectrograms
- YIN pitch detection
- Audio fingerprinting
- Serial communication
- Embedded systems
- Multithreaded desktop applications
- PyQt5 application development


If you find a bug or have an idea that could make HarmonyHub better, feel free to open an issue or submit a pull request.

— AarusH Thakur

## License

This project is licensed under the MIT License.
