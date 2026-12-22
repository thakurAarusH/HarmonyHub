# HarmonyHub

HarmonyHub listens to sound and shows you what's inside it.

A tiny microphone sits on an ESP32 board. The ESP32 sends the audio over USB to your laptop, and the HarmonyHub app shows it live: the wave, the frequencies, the note being played, how in tune it is, and what kind of sound it is (speech, music, a clap). It can also record audio and recognise songs you've saved to its library, a bit like Shazam but fully offline. A small OLED screen on the board shows the note too, so you can see it without looking at the laptop.

It was built next to a little music synthesizer (more on that [below](#the-synth)), so that whatever the synth played could be captured, measured and understood properly.

![HarmonyHub on a breadboard: ESP32, INMP441 microphone and OLED](assets/setup.jpg)

<p align="center"><i>The whole thing: ESP32 board, INMP441 microphone (the round one on the right) and the OLED, on one breadboard.</i></p>

---

## Contents

- [What the app does](#what-the-app-does)
- [The synth](#the-synth)
- [What you need to buy](#what-you-need-to-buy)
- [Wiring](#wiring)
- [Get it working in one day](#get-it-working-in-one-day)
- [Things to try once it works](#things-to-try-once-it-works)
- [Ideas for the next batch](#ideas-for-the-next-batch)
- [How the code is laid out](#how-the-code-is-laid-out)
- [Who made this](#who-made-this)

---

## What the app does

**Live.** This is the main screen. It shows the sound wave, a spectrum (which frequencies are loud right now), a scrolling spectrogram (the same thing over time), the current note, the volume, and how fast everything is running. The delay from the mic to the screen is about 20 ms, so it feels instant.

![Live screen](assets/live.png)

**Tuner.** Play a note and the needle shows how sharp or flat you are, in cents (100 cents = one semitone). It's accurate to about ±2 cents between 75 Hz and 1.2 kHz. There are presets for guitar, drop D, bass, ukulele and violin that highlight the string you're closest to.

**Song ID.** Add songs to a library, either by importing a file (WAV, MP3, FLAC, OGG) or by recording them from the mic. Then play one near the mic and press **Identify now** (or Space). It works without the internet.

| Tuner | Song ID |
|-------|---------|
| ![Tuner](assets/tuner.png) | ![Song ID](assets/songid.png) |

**Recordings.** Press Ctrl+R anywhere to record. Recordings show up here with a waveform preview, and you can play, rename, delete or add them to the song library.

![Recordings](assets/recordings.png)

**Also:**
- Noise reduction that learns your room's background hum and hiss by itself.
- Sound type: silence, speech, music, clap or drums.
- The OLED on the board shows the note, a tuner needle, the sound type and a volume bar.
- Unplug the board and plug it back in: the app reconnects by itself.
- **Demo mode** (`./run.sh --demo`) plays a built-in test sound, so you can try every screen without any hardware.

<p align="center"><img src="assets/hardware.png" width="640" alt="The OLED showing the note D#3 and the sound type Music"></p>
<p align="center"><i>The OLED showing the note it hears (D#3) and the sound type (Music).</i></p>

---

## The synth

![The HarmonyHub synth: Arduino Nano, 8 buttons, 8 knobs and a speaker on a custom PCB](assets/synth.jpg)

This is a small keyboard synthesizer on a custom green PCB. It has 8 buttons that play one octave (Sa Re Ga Ma Pa Dha Ni Sa, which is C D E F G A B C), knobs that change how the notes sound, an Arduino Nano as the brain, and a little speaker driven by a class-D amplifier board (the purple one).

HarmonyHub and the synth go together. Play the synth near the mic and you can watch every note on the tuner, see the bend knob pull the pitch sharp or flat in cents, and see in the spectrum why it sounds buzzy: it makes square waves, which are full of harmonics.

### The buttons

Press a button to play its note. If you press more than one, only the lowest one plays.

| Button | Arduino pin | Note (sargam) | Note (western) | Frequency |
|--------|-------------|---------------|----------------|-----------|
| SW1 | D2 | Sa  | C4 | 261.63 Hz |
| SW2 | D3 | Re  | D4 | 293.66 Hz |
| SW3 | D4 | Ga  | E4 | 329.63 Hz |
| SW4 | D5 | Ma  | F4 | 349.23 Hz |
| SW5 | D6 | Pa  | G4 | 392.00 Hz |
| SW6 | D7 | Dha | A4 | 440.00 Hz |
| SW7 | D8 | Ni  | B4 | 493.88 Hz |
| SW8 | D9 | Sa (high) | C5 | 523.25 Hz |

### What each knob does

Every knob has its own job. Turn one while holding a note and you'll hear (and see in HarmonyHub) what it does.

| Knob pin | Job | What happens when you turn it |
|----------|-----|-------------------------------|
| **A0** | Octave | Three positions. Left third: one octave **down**. Middle: normal. Right third: one octave **up**. |
| **A1** | Pitch bend | Slides the note smoothly from about 10% flat to 10% sharp (roughly 2 semitones each way). Middle = exactly in tune. Great for testing the tuner. |
| **A2** | Transpose | Shifts the whole keyboard in semitone steps, from 3 down to 3 up. Lets you play in other keys. |
| **A3** | Sustain | How long a note keeps ringing after you let go: from 0 (stops right away) up to 1.5 seconds. |
| **A4** | Tremolo | Chops the sound on and off. Fully left = smooth, steady note. Turn it up and the note pulses faster, from about 4 to 20 times a second. |

The board has room for 8 knobs, but the code only uses these five. The other knobs are spare, so you can give them a job.

### Synth code

There are two versions in [`synth/`](synth):

- [`synth/octave_only/octave_only.ino`](synth/octave_only/octave_only.ino) is the first version: 8 buttons and only the octave knob. Start here if you're building it for the first time.
- [`synth/harmony_synth/harmony_synth.ino`](synth/harmony_synth/harmony_synth.ino) is the full version with all five knobs. It also prints the frequency it's playing to the Serial Monitor (9600 baud), which is handy for checking against HarmonyHub.

To upload: open the `.ino` in Arduino IDE, choose **Tools → Board → Arduino Nano**, pick the port, and upload. If it fails with a "not in sync" error, choose **Tools → Processor → ATmega328P (Old Bootloader)**. Most cheap Nano clones need this.

### No PCB? Build it on a breadboard

The PCB just makes it neat. The same circuit on a breadboard:

- **Buttons:** one leg to the pin (D2 to D9), the other leg to GND. No resistor needed: the code turns on the Nano's built-in pull-ups.
- **Knobs:** each pot has 3 legs. Outer legs go to 5V and GND, and the middle leg goes to A0, A1, A2, A3 or A4.
- **Sound, simplest way:** a passive piezo buzzer from D10 to GND, with a 100 Ω resistor in series.
- **Sound, louder (what the PCB uses):** D10 to the amp's input +, GND to input −, 5V and GND to the amp's power pins, and the speaker on the amp's output.

---

## What you need to buy

These are the exact parts used here. All of them are easy to find in electronics shops and online.

### For HarmonyHub (the listener)

| Part | Exact model | Qty | Notes |
|------|-------------|-----|-------|
| Microcontroller | **ESP32 DevKit V1**, 30-pin, ESP-WROOM-32 module | 1 | The black board in the photo. CP2102 or CH340 USB chip both work. |
| Microphone | **INMP441** I2S MEMS mic module | 1 | The small round board with 6 pins. It's a digital mic, so no extra amplifier is needed. |
| Screen (optional) | **0.96" SSD1306 OLED, 128×64, I2C**, 4 pins | 1 | Pins are GND VCC SCL SDA. The app works without it. |
| Breadboard | Half size, 400 points | 1 | |
| Jumper wires | Male-to-male | ~12 | Keep the mic wires short, under 15 cm. |
| USB cable | Micro-USB **data** cable | 1 | Many cables only charge. That's the most common reason "nothing shows up". |
| Laptop | Linux, Windows or macOS with Python 3.10 to 3.12 | 1 | |

### For the synth (the player)

| Part | Exact model | Qty | Notes |
|------|-------------|-----|-------|
| Microcontroller | **Arduino Nano** (ATmega328P, mini-USB) | 1 | Clones with the CH340 chip are fine. |
| Buttons | 6×6 mm tactile push buttons | 8 | |
| Knobs | Trimmer potentiometers, 10 kΩ ("103") | 5 to 8 | The PCB has a mix of 10 kΩ and 5 kΩ. Any value from 5k to 100k works. |
| Amplifier | Small mono class-D amp board (PAM8302 type) | 1 | The purple board. Or skip it and use a piezo buzzer. |
| Speaker | 8 Ω, 1 to 2 W, small rectangular | 1 | |
| Terminal | 2-pin screw terminal | 1 | For the speaker wires. |
| Board | The custom PCB, or a breadboard | 1 | See [No PCB?](#no-pcb-build-it-on-a-breadboard) above. |
| USB cable | Mini-USB data cable | 1 | |

### Software (all free)

- [Arduino IDE 2](https://www.arduino.cc/en/software)
- In Arduino IDE, **Boards Manager**: "esp32 by Espressif Systems", version **2.0.17** (for the ESP32) and "Arduino AVR Boards" (for the Nano)
- In Arduino IDE, **Library Manager**: **Adafruit SSD1306** and **Adafruit GFX Library**
- Python 3.10 to 3.12 and Git

---

## Wiring

### INMP441 microphone → ESP32

| Mic pin | ESP32 pin | |
|---------|-----------|---|
| VDD | **3V3** | Never 5V. It will kill the mic. |
| GND | GND | |
| SCK | **GPIO 14** (D14) | |
| WS  | **GPIO 15** (D15) | Easy to swap with SCK by mistake. Double-check. |
| SD  | **GPIO 32** (D32) | |
| L/R | GND | |

### OLED → ESP32

| OLED pin | ESP32 pin |
|----------|-----------|
| VCC | 3V3 |
| GND | GND |
| SDA | **GPIO 21** (D21) |
| SCL | **GPIO 22** (D22) |

The full guide, with a troubleshooting table, is in [docs/HARDWARE.md](docs/HARDWARE.md).

---

## Get it working in one day

You can go from a bag of parts to playing with it in one day. Here's a plan.

### Morning: build the listener (about 2 hours)

1. Put the ESP32 across the middle of the breadboard so each side has free holes.
2. Wire the mic and OLED exactly as in [Wiring](#wiring). Check every wire against the table twice. Most problems are one wrong wire.
3. Install Arduino IDE, the esp32 board package (2.0.17) and the two Adafruit libraries.
4. Open `firmware/harmony_hub_firmware/harmony_hub_firmware.ino`. Choose **Tools → Board → ESP32 Dev Module** and your port, then click Upload. If it hangs at "Connecting...", hold the **BOOT** button on the board until it starts writing.
5. The OLED should say **HarmonyHub** and then **Waiting for app**. If it does, the board is good.

### Midday: run the app (about 30 minutes)

Close the Arduino Serial Monitor first (it blocks the port). Then:

**Linux / macOS**
```bash
git clone https://github.com/thakurAarusH/HarmonyHub.git
cd HarmonyHub
./run.sh
```

**Windows**
```bat
git clone https://github.com/thakurAarusH/HarmonyHub.git
cd HarmonyHub
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

The first run takes a minute to install things. After that the window opens and finds the board by itself. The dot at the bottom left turns green when audio is coming in. Talk near the mic and the wave should move.

If something's wrong, open **Settings → Connection details**. It tells you what it sees: which port, whether audio is arriving, and whether the mic is sending anything at all. On Linux, if you get "permission denied", run `sudo usermod -aG dialout $USER` and log out and back in.

No hardware yet? `./run.sh --demo` (or `python main.py --demo`) runs everything with a test sound.

### Afternoon: build the synth (about 2 hours)

1. Build it on the PCB or a breadboard (see [The synth](#the-synth)).
2. Upload `synth/octave_only/octave_only.ino` first and check every button plays a note.
3. Then upload `synth/harmony_synth/harmony_synth.ino` and try each knob.

### Evening: play

Put the synth next to the mic and work through the list below.

---

## Things to try once it works

- **Is the synth in tune?** Open the Tuner, put the bend knob (A1) in the middle and play Dha. It should read A4, 440 Hz. How close is it? The Nano's `tone()` can only make certain frequencies, so it won't be perfect. Find out how far off each note is.
- **Watch the bend.** Hold a note and slowly turn A1. Watch the needle move in cents.
- **See the harmonics.** On the Live screen, play one note and look at the spectrum. A square wave has peaks at 1×, 3×, 5×, 7× the note frequency. Now whistle the same note. Whistling is almost a pure sine, so you'll see mostly one peak.
- **Octaves.** Play Sa with A0 on low, middle and high. The frequency should halve and double exactly.
- **Tremolo on the waveform.** Turn A4 up and watch the wave chop on and off.
- **Song ID with the synth.** Record a short tune on the synth from the Song ID page, then play it again later and press **Identify now**.
- **Sound types.** Clap, talk, play music from your phone, stay silent. See what the classifier says and when it gets it wrong.
- **Noise.** Turn on a fan, turn noise reduction on and off in Settings, and compare the spectrum.

---

## Ideas for the next batch

HarmonyHub works, but there's a lot more it could do. If you're picking this up, here are some ideas, roughly from easiest to hardest, with a hint for where to start.

1. **Sargam mode in the tuner.** Show Sa Re Ga instead of C D E, relative to a Sa you choose. Note names come from `app/core/notes.py`, so start there and add a setting for which note is Sa.

2. **Use the spare synth knobs.** Three knobs aren't used yet. Ideas: volume, a vibrato that gently wobbles the pitch, or an arpeggiator that plays notes up and down automatically. Read them with `analogRead()` like the others in `harmony_synth.ino`.

3. **Let the synth and HarmonyHub talk.** The synth already prints its frequency over USB. Make the app read the synth's serial port too, and show "synth played X, mic heard Y". That gives you an automatic tuning check, and the start of an ear-training game: the synth plays a note, you sing it back, and the app scores you.

4. **Nicer synth sound.** `tone()` can only make buzzy square waves, one at a time. The [Mozzi](https://sensorium.github.io/Mozzi/) library for Arduino can make sine, saw and other waves, play chords, and shape notes so they fade in and out. Compare the new sounds on HarmonyHub's spectrum.

5. **Beat and BPM detection.** Find the moments where the volume jumps (onsets), then find how regularly they repeat. The classifier in `app/core/classifier.py` already finds onsets, so build on that.

6. **Chord detection.** Add up the spectrum's energy for each of the 12 notes (this is called a chroma vector), then compare it to patterns for major and minor chords. Add it as a new card on the Live page.

7. **A real ML sound classifier.** The current one uses hand-made rules. Record lots of short clips of each sound type with the Recorder, train a small model (scikit-learn is enough), and swap it in behind the same `classify()` function.

8. **Wireless.** The ESP32 has Wi-Fi. Send the audio frames over UDP instead of USB, and write a `WifiSource` in Python that works like `app/core/serial_link.py`. Look at `app/core/demo_source.py` to see how small a source can be. Then the board can run from a power bank anywhere in the room.

9. **A standalone tuner.** Run the pitch detection on the ESP32 itself and show the needle only on the OLED. Add a battery and a 3D-printed case, and you have a pocket tuner. The Python version in `app/core/pitch.py` (YIN) is the algorithm to port.

10. **A proper PCB for HarmonyHub.** The synth has one; the listener is still on a breadboard. Design one in KiCad with the ESP32, mic and OLED. It's a good first PCB, because the wiring is already known to work.

11. **LED visualizer.** Add a WS2812 LED strip to the ESP32 and make it light up with the spectrum or the note being played.

Whatever you build, keep the [Demo mode](#get-it-working-in-one-day) working, so people without hardware can still try it.

---

## How the code is laid out

```
HarmonyHub
├── app
│   ├── core        audio maths with no GUI: serial protocol, pitch, noise reduction,
│   │               classifier, song fingerprinting, recorder
│   ├── workers     background threads: audio engine, song identifier
│   ├── ui          the window, pages, graphs and theme (PyQt5)
│   ├── config.py   every number you might want to change, in one place
│   └── state.py    settings and connection state shared by all pages
├── firmware        ESP32 code for the listener
├── synth           Arduino Nano code for the synth
├── docs            hardware guide and troubleshooting
├── assets          photos and screenshots
├── main.py         starts the app
└── run.sh          sets up Python and starts the app
```

How the sound travels:

```
INMP441 mic ──I2S──▶ ESP32 ──USB──▶ HarmonyHub app ──▶ screens
                     │                     │
                     │  removes DC,         ├ noise reduction
                     │  filters, packs      ├ pitch (YIN), sound type
                     │  into frames         ├ graphs and tuner
                     ▼                      └ song ID
                    OLED ◀──── note, tuner, volume sent back ────┘
```

The ESP32 records at 16 kHz and sends 8000 samples a second in small binary packets of 128 samples (16 ms). The app processes each packet in well under a millisecond. Recordings, the song library and session logs are saved in `recordings/` and `logs/` and are not uploaded to git.

---

## Who made this

HarmonyHub was built by **AarusH Thakur** as part of his **ELC activity internship at Thapar Institute of Engineering and Technology (Thapar University), Patiala**.

During the same internship he also built the synth above. HarmonyHub was made to go with it, to capture the sound it makes and analyze it properly: is it in tune, what does the wave look like, and what's happening in the spectrum.

It's left here for the students who come after, so you don't start from zero. Pick it up, break it, improve it, and build something new on top of it. If you add something, open a pull request or an issue so the next batch gets it too.

## License

MIT. Use it, change it, share it. See [LICENSE](LICENSE).
