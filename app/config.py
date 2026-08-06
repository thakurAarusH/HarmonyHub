"""
my single source of truth for paths and hardware or protocol constants."""

import os


#  Paths

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS_DIR = os.path.join(APP_ROOT, "logs")
RECORDINGS_DIR = os.path.join(APP_ROOT, "recordings")
FINGERPRINTS_DIR = os.path.join(APP_ROOT, "recordings", "_fingerprints")

for _d in (LOGS_DIR, RECORDINGS_DIR, FINGERPRINTS_DIR):
    os.makedirs(_d, exist_ok=True)


#  Audio / Serial protocol
#  Firmware: I2S runs at 16000 Hz, SEND_EVERY = 2 -> 8000 samples/sec out.

SAMPLE_RATE = 8000
DEFAULT_SERIAL_PORT = "/dev/ttyUSB0"
DEFAULT_BAUD_RATE = 921600
SERIAL_CHUNK_SAMPLES = 256           
CONNECTION_TIMEOUT_S = 2.0           


#  DSP window sizes

WAVEFORM_WINDOW_SAMPLES = SAMPLE_RATE * 2     
FFT_SIZE = 2048                                
CLASSIFY_WINDOW_SAMPLES = SAMPLE_RATE * 1
CLASS_INTERVAL_S = 0.3
SILENCE_RMS_THRESHOLD = 150.0

# Waterfall (spectrogram) history depth, in FFT frames
WATERFALL_HISTORY_ROWS = 120


#  Pitch detector (YIN tuning)

PITCH_MIN_FREQ = 70.0
PITCH_MAX_FREQ = 1200.0
PITCH_THRESHOLD = 0.12
PITCH_SMOOTHING_FRAMES = 10
REFERENCE_PITCH_HZ = 440.0   


#  Song identifier (local fingerprint matcher,haha)

FINGERPRINT_SAMPLE_RATE = SAMPLE_RATE
FINGERPRINT_WINDOW_S = 8.0             
FINGERPRINT_MIN_SCORE = 15
FINGERPRINT_FFT_WINDOW = 1024
FINGERPRINT_FFT_HOP = 512
FINGERPRINT_FAN_OUT = 5
FINGERPRINT_MAX_PAIR_DELTA_S = 2.0


#  App metadata

APP_NAME = "HarmonyHub"
APP_VERSION = "1.6.7"

APP_AUTHOR = "Aarush Thakur"
APP_DESCRIPTION = "Real Time Audio Analysis Platform"

APP_GITHUB = "https://github.com/thakurAarusH/HarmonyHub"

FIRMWARE_VERSION_EXPECTED = "1.0.0"
