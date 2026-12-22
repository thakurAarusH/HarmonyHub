"""
Wraps the audio source (ESP32 serial link or demo generator) and the DSP
modules in Qt signals for the UI. This is the only place where app/core/*
meets Qt.

Threading: the source calls _handle_raw_chunk on its own background thread.
All DSP (noise reduction, pitch, classification) runs right there, and only
the small results are emitted as signals. Qt sees that the emitting thread
differs from the receivers' thread and queues the delivery onto the GUI
thread, so the GUI only has to paint.
"""

import time
import collections

import numpy as np
from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.core.serial_link import SerialLink
from app.core.demo_source import DemoSource
from app.core.noise_reduction import SpectralNoiseReducer
from app.core.noise_floor import NoiseFloorTracker
from app.core.pitch import PitchDetector
from app.core.classifier import SoundClassifier
from app.core.recorder import Recorder
from app.core.session_logger import SessionLogger
from app.config import (
    PITCH_FRAME_SIZE, CLASSIFY_WINDOW_SAMPLES, CLASS_INTERVAL_S, SAMPLE_RATE,
    REFERENCE_PITCH_HZ,
)

DEMO_PORT = "demo"
VU_INTERVAL_S = 0.1
CENTS_INTERVAL_S = 0.066
_FULL_SCALE = 32767.0


class AudioEngine(QtCore.QObject):
    """One AudioEngine per connection. Call start() to open the source and
    stop() before dropping it so the thread and log file close cleanly."""

    samples_ready = pyqtSignal(np.ndarray)                # processed int16 chunk
    pitch_ready = pyqtSignal(float, str, float, float)    # freq_hz, note, confidence, cents
    classification_ready = pyqtSignal(str, float)         # label, confidence
    connection_changed = pyqtSignal(bool)
    info_received = pyqtSignal(str)                       # text from the firmware
    recording_changed = pyqtSignal(bool)
    recording_saved = pyqtSignal(str)

    def __init__(self, port: str, baud: int, reference_hz: float = REFERENCE_PITCH_HZ,
                 parent=None):
        super().__init__(parent)
        self.port = port
        self.baud = baud

        self.noise_reducer: SpectralNoiseReducer | None = None   # sized from the first chunk
        self.pitch_detector = PitchDetector(reference_hz=reference_hz)
        self.classifier = SoundClassifier()
        # Real rooms are louder than any fixed "silence" level, so the pitch and
        # classifier silence gate follows the measured floor of the cleaned signal.
        self._out_floor: NoiseFloorTracker | None = None
        self.recorder = Recorder()
        self.session_logger = SessionLogger()

        self.noise_reduction_enabled = True
        self.mode = "LIVE"

        self._pitch_buffer = np.zeros(PITCH_FRAME_SIZE, dtype=np.float32)
        self._pitch_filled = 0
        self._class_buffer = np.zeros(CLASSIFY_WINDOW_SAMPLES, dtype=np.float32)
        self._class_filled = 0
        self._last_class_time = 0.0
        self._last_vu_time = 0.0
        self._last_cents_time = 0.0

        self._current_note = "--"
        self._current_class = "-"

        # real measured per-chunk processing time, shown as part of "Latency"
        self._process_times_ms = collections.deque(maxlen=60)
        self.last_emit_perf = 0.0

        if port == DEMO_PORT:
            self.source = DemoSource(
                on_samples=self._handle_raw_chunk,
                on_connection_changed=self._handle_connection_changed,
                on_info=self.info_received.emit)
        else:
            self.source = SerialLink(
                port, baud,
                on_samples=self._handle_raw_chunk,
                on_connection_changed=self._handle_connection_changed,
                on_info=self.info_received.emit)

    # ── lifecycle ────────────────────────────────────────────────
    def start(self):
        self.source.start()

    def stop(self):
        self.source.send_status(False)
        self.source.stop()
        # wait for the thread so no callback fires into a deleted QObject;
        # the serial read timeout is 50 ms so this returns quickly
        self.source.join(timeout=2.0)
        if self.recorder.is_recording:
            path = self.recorder.stop()
            if path:
                self.recording_saved.emit(path)
        self.session_logger.close()

    @property
    def is_demo(self) -> bool:
        return self.port == DEMO_PORT

    @property
    def is_connected(self) -> bool:
        return self.source.connected

    @property
    def avg_process_time_ms(self) -> float:
        if not self._process_times_ms:
            return 0.0
        return sum(self._process_times_ms) / len(self._process_times_ms)

    # ── actions the UI calls ─────────────────────────────────────
    def toggle_recording(self):
        if self.recorder.is_recording:
            path = self.recorder.stop()
            self.source.send_recording(False)
            self.recording_changed.emit(False)
            if path:
                self.recording_saved.emit(path)
        else:
            self.recorder.start()
            self.source.send_recording(True)
            self.recording_changed.emit(True)

    def set_noise_reduction_enabled(self, enabled: bool):
        self.noise_reduction_enabled = enabled

    def set_reference_pitch(self, hz: float):
        self.pitch_detector.reference_hz = hz

    def set_logging_enabled(self, enabled: bool):
        self.session_logger.enabled = enabled

    def set_mode(self, mode: str):
        """mode: 'LIVE' | 'TUNER' | 'SONGID'. Clears pitch history when entering
        the tuner so a stale note doesn't flash for the first few frames."""
        self.mode = mode
        self.source.send_mode(mode)
        if mode == "TUNER":
            self.pitch_detector.reset()

    def send_song_status(self, status: str, title: str = ""):
        self.source.send_song_status(status, title)

    # ── callbacks: everything below runs on the source thread ───
    @staticmethod
    def _push(buf: np.ndarray, chunk: np.ndarray):
        n = len(chunk)
        if n >= len(buf):
            buf[:] = chunk[-len(buf):]
        else:
            buf[:-n] = buf[n:]
            buf[-n:] = chunk

    def _handle_raw_chunk(self, raw_chunk: np.ndarray):
        t_start = time.perf_counter()

        if self.noise_reducer is None or self.noise_reducer.hop != len(raw_chunk):
            self.noise_reducer = SpectralNoiseReducer(hop=len(raw_chunk))
            self._out_floor = NoiseFloorTracker(SAMPLE_RATE / len(raw_chunk))

        if self.noise_reduction_enabled:
            processed = self.noise_reducer.process(raw_chunk)
        else:
            self.noise_reducer.process(raw_chunk)   # keep the noise estimate warm
            processed = raw_chunk.astype(np.float32)

        silence = self._out_floor.update(processed)
        self.pitch_detector.silence = silence
        self.classifier.silence = silence

        processed_i16 = np.clip(processed, -32768, 32767).astype(np.int16)
        n = len(processed_i16)

        self._push(self._pitch_buffer, processed_i16)
        self._pitch_filled = min(len(self._pitch_buffer), self._pitch_filled + n)
        self._push(self._class_buffer, processed_i16)
        self._class_filled = min(len(self._class_buffer), self._class_filled + n)

        if self.recorder.is_recording:
            self.recorder.write(processed_i16)

        self.last_emit_perf = time.perf_counter()
        self.samples_ready.emit(processed_i16)

        now = time.time()

        if now - self._last_vu_time >= VU_INTERVAL_S:
            self._last_vu_time = now
            rms = float(np.sqrt(np.mean(processed_i16.astype(np.float32) ** 2)))
            db = 20.0 * np.log10(rms / _FULL_SCALE + 1e-9)
            self.source.send_vu(int(np.clip((db + 60.0) / 60.0 * 100.0, 0, 100)))

        if self._pitch_filled >= len(self._pitch_buffer):
            freq, note, conf, cents = self.pitch_detector.detect(self._pitch_buffer)
            if note != self._current_note:
                self._current_note = note
                self.source.send_note(note)
                self.session_logger.log(note=note, note_conf=conf)
            if self.mode == "TUNER" and now - self._last_cents_time >= CENTS_INTERVAL_S:
                self._last_cents_time = now
                self.source.send_cents(int(round(cents)) if note != "--" else 0)
            self.pitch_ready.emit(freq, note, conf, cents)

        if now - self._last_class_time >= CLASS_INTERVAL_S and self._class_filled >= SAMPLE_RATE // 4:
            self._last_class_time = now
            window = self._class_buffer[-self._class_filled:]
            label, conf = self.classifier.classify(window)
            if label != self._current_class:
                self._current_class = label
                self.source.send_class(label)
                self.session_logger.log(sound=label, sound_conf=conf)
            self.classification_ready.emit(label, conf)

        self._process_times_ms.append((time.perf_counter() - t_start) * 1000.0)

    def _handle_connection_changed(self, connected: bool):
        self.connection_changed.emit(connected)
