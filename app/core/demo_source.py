"""
Synthetic audio source with the same interface as SerialLink.

Runs in real time and loops through plucked guitar strings (slightly out of
tune, so the tuner has something to do), a short melody, claps and silence.
Lets the whole app be exercised without the ESP32 plugged in: python main.py --demo
"""

import threading
import time

import numpy as np

from app.config import SAMPLE_RATE, SERIAL_CHUNK_SAMPLES


def _pluck(freq: float, seconds: float, sr: int, rng) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    env = np.exp(-t * 2.2) * np.minimum(1.0, t * 400)
    sig = np.zeros(n)
    for h, amp in enumerate((1.0, 0.55, 0.35, 0.2, 0.12), start=1):
        if freq * h < sr / 2:
            sig += amp * np.sin(2 * np.pi * freq * h * t + rng.uniform(0, 2 * np.pi))
    return sig * env


def _clap(seconds: float, sr: int, rng) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    return rng.normal(0, 1, n) * np.exp(-t * 40)


def build_demo_track(sr: int = SAMPLE_RATE, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    parts = []
    # guitar strings, each a little sharp or flat
    for freq, cents in ((82.41, -18), (110.0, 6), (146.83, 0), (196.0, 22), (246.94, -7), (329.63, 3)):
        parts.append(_pluck(freq * 2 ** (cents / 1200), 2.2, sr, rng) * 9000)
    parts.append(np.zeros(int(0.8 * sr)))
    # a short melody
    for midi in (60, 62, 64, 65, 67, 69, 71, 72, 67, 64, 60):
        parts.append(_pluck(440 * 2 ** ((midi - 69) / 12), 0.45, sr, rng) * 8000)
    parts.append(np.zeros(int(0.8 * sr)))
    # claps
    for _ in range(4):
        parts.append(_clap(0.12, sr, rng) * 12000)
        parts.append(np.zeros(int(0.5 * sr)))
    parts.append(np.zeros(int(1.5 * sr)))
    track = np.concatenate(parts)
    track += rng.normal(0, 25, len(track))       # mic self-noise
    return np.clip(track, -32768, 32767).astype(np.int16)


class DemoSource(threading.Thread):
    def __init__(self, on_samples, on_connection_changed, on_info=None):
        super().__init__(daemon=True)
        self.on_samples = on_samples
        self.on_connection_changed = on_connection_changed
        self.on_info = on_info
        self._stop_flag = threading.Event()

        self.port = "demo"
        self.requested_port = "demo"
        self.baud = 0
        self.connected = False
        self.last_error = ""
        self.protocol = "demo"
        self.firmware_info = "Demo signal generator"
        self.bad_frames = 0
        self.last_data_time = 0.0
        self.samples_received = 0
        self.ser = None

    # outbound commands are accepted and ignored
    def send_command(self, cmd): pass
    def send_note(self, note): pass
    def send_cents(self, cents): pass
    def send_vu(self, level): pass
    def send_status(self, connected): pass
    def send_recording(self, recording): pass
    def send_class(self, label): pass
    def send_mode(self, mode): pass
    def send_song_status(self, status, title=""): pass

    def stop(self):
        self._stop_flag.set()

    def is_data_flowing(self, timeout_s: float) -> bool:
        return self.connected and (time.time() - self.last_data_time) < timeout_s

    def run(self):
        track = build_demo_track()
        n = SERIAL_CHUNK_SAMPLES
        period = n / SAMPLE_RATE
        pos = 0
        self.connected = True
        self.on_connection_changed(True)
        if self.on_info:
            self.on_info(self.firmware_info)
        next_t = time.perf_counter()
        while not self._stop_flag.is_set():
            if pos + n > len(track):
                pos = 0
            chunk = track[pos:pos + n].copy()
            pos += n
            self.last_data_time = time.time()
            self.samples_received += n
            self.on_samples(chunk)
            next_t += period
            delay = next_t - time.perf_counter()
            if delay > 0:
                self._stop_flag.wait(delay)
            elif delay < -0.5:
                next_t = time.perf_counter()
        self.connected = False
        self.on_connection_changed(False)
