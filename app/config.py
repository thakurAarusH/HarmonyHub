"""
Single source of truth for paths and hardware / protocol constants.
"""

import os


#  Paths

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS_DIR = os.path.join(APP_ROOT, "logs")
RECORDINGS_DIR = os.path.join(APP_ROOT, "recordings")
FINGERPRINTS_DIR = os.path.join(APP_ROOT, "recordings", "_fingerprints")

for _d in (LOGS_DIR, RECORDINGS_DIR, FINGERPRINTS_DIR):
    os.makedirs(_d, exist_ok=True)


#  Audio / Serial protocol
#  Firmware: I2S runs at 16000 Hz and is decimated by 2 -> 8000 samples/sec out,
#  sent as binary frames (see firmware/harmony_hub_firmware/harmony_hub_firmware.ino).

SAMPLE_RATE = 8000
DEFAULT_SERIAL_PORT = "auto"         # "auto" = pick the first port that looks like an ESP32
DEFAULT_BAUD_RATE = 921600
SERIAL_CHUNK_SAMPLES = 128           # 16 ms of audio per processing step
CONNECTION_TIMEOUT_S = 2.0           # no audio for this long -> "no data" warning
RECONNECT_INTERVAL_S = 1.0           # retry period after the board is unplugged

# Binary frame layout (ESP32 -> PC):
#   0xA5 0x5A | type u8 | length u16 LE | payload | checksum u8 (sum of payload)
FRAME_MAGIC = b"\xA5\x5A"
FRAME_TYPE_AUDIO = 0x01              # payload = int16 LE samples
FRAME_TYPE_INFO = 0x02               # payload = ASCII text, e.g. "HELLO fw=2.0.0 sr=8000"

# USB-serial bridges used on common ESP32 dev boards (vendor ids)
ESP32_USB_VIDS = {
    0x10C4: "CP210x",
    0x1A86: "CH340",
    0x303A: "Espressif USB",
    0x0403: "FTDI",
}


#  DSP window sizes

WAVEFORM_WINDOW_SAMPLES = SAMPLE_RATE * 2
FFT_SIZE = 2048                      # spectrum display resolution (~3.9 Hz/bin)
PITCH_FRAME_SIZE = 1024              # 128 ms analysis window for YIN
CLASSIFY_WINDOW_SAMPLES = SAMPLE_RATE * 1
CLASS_INTERVAL_S = 0.3
SILENCE_RMS_THRESHOLD = 150.0

# Waterfall (spectrogram) history depth, in rows
WATERFALL_HISTORY_ROWS = 160

# Frequency range shown on the spectrum / waterfall (log axis)
DISPLAY_MIN_FREQ = 40.0
DISPLAY_MAX_FREQ = SAMPLE_RATE / 2


#  Pitch detector (YIN tuning)

PITCH_MIN_FREQ = 70.0
PITCH_MAX_FREQ = 1200.0
PITCH_THRESHOLD = 0.12
PITCH_SMOOTHING_FRAMES = 5
REFERENCE_PITCH_HZ = 440.0


#  Song identifier (local fingerprint matcher)

FINGERPRINT_SAMPLE_RATE = SAMPLE_RATE
FINGERPRINT_WINDOW_S = 8.0
FINGERPRINT_ADD_WINDOW_S = 20.0      # length captured when adding a track live
FINGERPRINT_MIN_SCORE = 12
FINGERPRINT_FFT_WINDOW = 1024
FINGERPRINT_FFT_HOP = 256
FINGERPRINT_FAN_OUT = 6
FINGERPRINT_MAX_PAIR_FRAMES = 40     # ~1.3 s target zone
FINGERPRINT_FORMAT_VERSION = 2


#  App metadata

APP_NAME = "HarmonyHub"
APP_VERSION = "2.0.0"
APP_AUTHOR = "Aarush Thakur"
APP_DESCRIPTION = "Real Time Audio Analysis Platform"
APP_GITHUB = "https://github.com/thakurAarusH/HarmonyHub"

FIRMWARE_VERSION_EXPECTED = "2.0.0"
