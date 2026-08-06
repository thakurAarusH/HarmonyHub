"""
app/config.py
==============
Single source of truth for paths and hardware/protocol constants.

Nothing in here is a "design" decision (colors/spacing live in ui/theme.py) —
this file is the boring, load-bearing configuration that the DSP engine and
the serial protocol both depend on being correct.
"""

import os

# ─────────────────────────────────────────────────────────────────
#  Paths
# ─────────────────────────────────────────────────────────────────
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS_DIR = os.path.join(APP_ROOT, "logs")
RECORDINGS_DIR = os.path.join(APP_ROOT, "recordings")
FINGERPRINTS_DIR = os.path.join(APP_ROOT, "recordings", "_fingerprints")

for _d in (LOGS_DIR, RECORDINGS_DIR, FINGERPRINTS_DIR):
    os.makedirs(_d, exist_ok=True)

# ─────────────────────────────────────────────────────────────────
#  Audio / Serial protocol
#  These MUST match firmware/harmony_hub_firmware.ino exactly.
#  Firmware: I2S runs at 16000 Hz, SEND_EVERY = 2 -> 8000 samples/sec out.
# ─────────────────────────────────────────────────────────────────
SAMPLE_RATE = 8000
DEFAULT_SERIAL_PORT = "/dev/ttyUSB0"
DEFAULT_BAUD_RATE = 921600
SERIAL_CHUNK_SAMPLES = 256           # matches BUFFER_LEN in the .ino
CONNECTION_TIMEOUT_S = 2.0           # no data for this long -> "disconnected"

# ─────────────────────────────────────────────────────────────────
#  DSP window sizes
# ─────────────────────────────────────────────────────────────────
WAVEFORM_WINDOW_SAMPLES = SAMPLE_RATE * 2     # 2 seconds visible
FFT_SIZE = 2048                                # ~3.9 Hz resolution at 8kHz
CLASSIFY_WINDOW_SAMPLES = SAMPLE_RATE * 1
CLASS_INTERVAL_S = 0.3
SILENCE_RMS_THRESHOLD = 150.0

# Waterfall (spectrogram) history depth, in FFT frames
WATERFALL_HISTORY_ROWS = 120

# ─────────────────────────────────────────────────────────────────
#  Pitch detector (YIN) tuning
# ─────────────────────────────────────────────────────────────────
PITCH_MIN_FREQ = 70.0
PITCH_MAX_FREQ = 1200.0
PITCH_THRESHOLD = 0.12
PITCH_SMOOTHING_FRAMES = 10
REFERENCE_PITCH_HZ = 440.0   # A4 — standard concert pitch, adjustable in Settings

# ─────────────────────────────────────────────────────────────────
#  Song identifier (local fingerprint matcher)
# ─────────────────────────────────────────────────────────────────
FINGERPRINT_SAMPLE_RATE = SAMPLE_RATE
FINGERPRINT_WINDOW_S = 8.0             # seconds of audio needed to attempt a match
# Calibrated empirically: 20 trials of unrelated random noise scored 0
# every time; even a heavily degraded 2-second real match (SNR ~4dB)
# scored 367+. 15 leaves a huge margin above the false-positive floor
# while still well below realistic weak matches.
FINGERPRINT_MIN_SCORE = 15
FINGERPRINT_FFT_WINDOW = 1024
FINGERPRINT_FFT_HOP = 512
FINGERPRINT_FAN_OUT = 5
FINGERPRINT_MAX_PAIR_DELTA_S = 2.0

# ─────────────────────────────────────────────────────────────────
#  App metadata (shown in the About page)
# ─────────────────────────────────────────────────────────────────
APP_NAME = "Harmony Hub"
APP_VERSION = "4.0.0"
FIRMWARE_VERSION_EXPECTED = "1.0.0"
GITHUB_URL_PLACEHOLDER = "https://github.com/your-username/harmony-hub"
