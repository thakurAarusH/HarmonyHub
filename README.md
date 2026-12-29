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
- [What you need for the listener](#what-you-need-for-the-listener)
- [Wiring](#wiring)
- [Setting it up](#setting-it-up)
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

The synth board comes ready to use, with its code already on it. You only need this section if you want to reflash it or change what it does.

The code is in [`synth/`](synth):

- [`synth/harmony_synth/harmony_synth.ino`](synth/harmony_synth/harmony_synth.ino) is the code on the board: 8 buttons and all five knobs. It also prints the frequency it's playing to the Serial Monitor (9600 baud), which is handy for checking against HarmonyHub.
- [`synth/octave_only/octave_only.ino`](synth/octave_only/octave_only.ino) is the first, simpler version, with only the octave knob. It's kept as a small example to read first.

To upload: install "Arduino AVR Boards" in the Boards Manager, open the `.ino` in Arduino IDE, choose **Tools → Board → Arduino Nano**, pick the port, and upload. If it fails with a "not in sync" error, choose **Tools → Processor → ATmega328P (Old Bootloader)**. Most Nano clones need this.

---

## What you need for the listener

The synth is handed over as it is. The listener is what you build. These are the exact parts used here:

| Part | Exact model | Qty | Notes |
|------|-------------|-----|-------|
| Microcontroller | **ESP32 DevKit V1**, 30-pin, ESP-WROOM-32 module | 1 | The black board in the photo. CP2102 or CH340 USB chip both work. |
| Microphone | **INMP441** I2S MEMS mic module | 1 | The small round board with 6 pins. It's a digital mic, so no extra amplifier is needed. |
| Screen | **0.96" SSD1306 OLED, 128×64, I2C**, 4 pins | 1 | Pins are GND VCC SCL SDA. The app works without it. |
| Breadboard | Half size, 400 points | 1 | |
| Jumper wires | Male-to-male | ~12 | Keep the mic wires short, under 15 cm. |
| USB cable | Micro-USB **data** cable | 1 | Many cables only charge. That's the most common reason "nothing shows up". |
| Laptop | Linux, Windows or macOS with Python 3.10 to 3.12 | 1 | |

### Software (all free)

- [Arduino IDE 2](https://www.arduino.cc/en/software)
- In Arduino IDE, **Boards Manager**: "esp32 by Espressif Systems", version **2.0.17**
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

## Setting it up

### 1. Wire and flash the ESP32

1. Put the ESP32 across the middle of the breadboard so each side has free holes.
2. Wire the mic and OLED exactly as in [Wiring](#wiring). Check every wire against the table twice. Most problems come down to one wrong wire.
3. Install Arduino IDE, the esp32 board package (2.0.17) and the two Adafruit libraries.
4. Open `firmware/harmony_hub_firmware/harmony_hub_firmware.ino`. Choose **Tools → Board → ESP32 Dev Module** and your port, then click Upload. If it hangs at "Connecting...", hold the **BOOT** button on the board until it starts writing.
5. The OLED should say **HarmonyHub** and then **Waiting for app**. If it does, the board is good.

### 2. Run the app

Close the Arduino Serial Monitor first, because it blocks the port. Then:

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

No hardware yet? `./run.sh --demo` (or `python main.py --demo`) runs everything with a built-in test sound.

### 3. Add the synth

Power the synth from any USB port or phone charger, and put its speaker about 20 to 30 cm from the mic. Open the **Tuner** page and press a button. You should see the note straight away.

---

## Things to try once it works

- **Is the synth in tune?** Open the Tuner, put the bend knob (A1) in the middle and play Dha. It should read A4, 440 Hz. How close is it? The Nano's `tone()` can't make every frequency exactly, so it won't be perfect. Find out how far off each note is.
- **Watch the bend.** Hold a note and slowly turn A1. Watch the needle move in cents.
- **See the harmonics.** On the Live screen, play one note and look at the spectrum. A square wave has peaks at 1×, 3×, 5×, 7× the note frequency. Now whistle the same note. Whistling is almost a pure sine, so you'll see mostly one peak.
- **Octaves.** Play Sa with A0 on low, middle and high. The frequency should halve and double exactly.
- **Tremolo on the waveform.** Turn A4 up and watch the wave chop on and off.
- **Song ID with the synth.** Record a short tune on the synth from the Song ID page, then play it again later and press **Identify now**.
- **Sound types.** Clap, talk, play music from your phone, stay silent. See what the classifier says and when it gets it wrong.
- **Noise.** Turn on a fan, turn noise reduction on and off in Settings, and compare the spectrum.

---

## Ideas for the next batch

These are real projects, each big enough for a semester. Each one teaches you something you'll use well beyond this project. You get a working system to start from, and a synth that can play known notes on demand, which most people learning audio never have.

**Start with idea 1.** It gives you a way to measure HarmonyHub, and every other idea is only worth something if you can show with numbers that it works.

### 1. Measure HarmonyHub like an engineer

The synth knows exactly what it played: it prints every frequency over USB. Read that and the app's output at the same time, and you have a free, perfectly labelled test set. Use it to measure:
- pitch error in cents for every note;
- how often the pitch jumps by a whole octave by mistake;
- the delay from key press to the note showing on screen;
- how all of these get worse with distance, volume and background noise.

Plot it, write it up, and find the weak spots.

*You'll learn:* how to design an experiment, which metrics matter, and how to tell "it seems to work" from "it works 97% of the time above 20 dB SNR".

### 2. Turn sound into sheet music

Right now HarmonyHub knows the pitch at each moment, but not where notes start and end. Write a transcriber that splits the pitch track into notes, each with a start, an end and a pitch, and saves them as a MIDI file (the `mido` library makes this easy). Then score it against the synth's ground truth from idea 1, using note-level precision and recall. The `mir_eval` library does this the standard way.

*You'll learn:* onset detection, segmentation, smoothing noisy signals (median filters, then HMMs), and how music research is actually evaluated.

### 3. Put a neural network on the ESP32

Replace the rule-based sound classifier with a small neural network that runs on the ESP32 itself:
1. Collect a dataset with the Recorder: claps, speech, the synth, silence, whatever you like.
2. Turn each clip into a log-mel spectrogram.
3. Train a tiny CNN in TensorFlow.
4. Quantize it to 8-bit and run it with TensorFlow Lite Micro. Edge Impulse is an easier way in for your first try.

Report accuracy (with a confusion matrix), RAM use and how long one prediction takes on the chip. Compare it against the current classifier in `app/core/classifier.py`.

*You'll learn:* the whole ML pipeline from raw data to a deployed model, and what changes when your model has to fit in 300 KB.

### 4. Find where a sound is coming from

Add a second INMP441 to the same data line, with its L/R pin on 3V3 instead of GND. The firmware already reads both I2S slots (it uses this to find the mic automatically). Change it to send both channels. A sound from the side reaches one mic slightly before the other; measure that delay with cross-correlation (GCC-PHAT is the robust version). Then convert it to an angle: `angle = asin(speed_of_sound × delay / mic_spacing)`.

At 16 kHz, one sample is 2.1 cm of sound travel, so you'll have to think hard about mic spacing and sub-sample interpolation.

*You'll learn:* cross-correlation, the real limits of sampling, and the basics of microphone arrays (the same idea used in smart speakers and sonar).

### 5. Give the synth a real sound engine

The synth uses `tone()`, which can only make square waves. Write your own oscillator instead:
- a timer interrupt that steps through a wavetable (this is called DDS), with fast PWM on D10 as the output;
- sine, triangle and sawtooth waves;
- an ADSR envelope, so notes fade in and out;
- two notes at once.

Then use HarmonyHub to check the theory. A sawtooth's harmonics should fall as 1/n, a square wave should only have odd harmonics, and high notes should show aliasing. Prove each one on the spectrum.

*You'll learn:* interrupts, fixed-point maths, and the sampling theorem as something you can hear and see, not just a formula.

### 6. Analyse Indian classical music

The synth already speaks in sargam. Go further:
- Detect the tonic (Sa) of a recording automatically.
- Plot the pitch contour to see meend and gamak (the slides and ornaments).
- Build pitch histograms folded into one octave, and check whether singers use just intonation or equal temperament.
- Once that works, try identifying ragas using the open [Saraga](https://mtg.github.io/saraga/) dataset of Hindustani and Carnatic recordings.

*You'll learn:* how to read and reproduce research papers in music information retrieval. This is an active research area, and a good one for a research intern.

### 7. Move the signal processing onto the ESP32

Port the pitch detector (`app/core/pitch.py`, the YIN algorithm) and the FFT to the ESP32 using Espressif's ESP-DSP library. You have a hard budget: a new block arrives every 16 ms, so everything has to finish in time. Try float versus fixed-point, split work across the two cores, count cycles, and check that the results match the Python version. At the end, the OLED becomes a standalone tuner that needs no laptop.

*You'll learn:* real-time embedded programming, profiling, and optimisation where every millisecond is measured.

### 8. Make the synth tune itself

Close the loop. HarmonyHub measures each synth note, works out how many cents off it is, and sends a correction back to the Nano over USB. The Nano stores the corrections in EEPROM and applies them. You'll find there's a limit: `tone()` can only produce frequencies its timer can divide down to. Explain that limit with maths, then get past it using the oscillator from idea 5.

*You'll learn:* feedback control, quantisation error, and designing a protocol between two devices.

### 9. Stream over Wi-Fi, properly

Send the audio over UDP instead of USB. Doing it well is the hard part:
- sequence numbers to detect lost packets;
- a jitter buffer to smooth out uneven arrival times;
- a way to hide the gaps when packets do get lost.

Measure latency and jitter and compare them with USB. On the app side, write a source that behaves like `app/core/serial_link.py`; `app/core/demo_source.py` shows how small a source can be.

*You'll learn:* real-time networking, the reason video calls stutter, and the trade-off between delay and reliability.

Whatever you build, keep demo mode (`--demo`) working, so anyone can try the app without hardware.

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
├── tests           automated tests, no hardware needed
├── main.py         starts the app
└── run.sh          sets up Python and starts the app
```

Run the tests with:

```bash
pip install -r requirements-dev.txt
python -m pytest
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

HarmonyHub was built by **AarusH Thakur** as part of a **research internship at Thapar Institute of Engineering and Technology, Patiala**.

During the same internship he also built the synth above. HarmonyHub was made to go with it, to capture the sound it makes and analyze it properly: is it in tune, what does the wave look like, and what's happening in the spectrum.

It's left here for the students who come after, so you don't start from zero. Pick it up, break it, improve it, and build something new on top of it. If you add something, open a pull request or an issue so the next batch gets it too.

## License

MIT. Use it, change it, share it. See [LICENSE](LICENSE).
