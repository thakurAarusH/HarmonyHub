"""
app/workers/audio_engine.py
==============================
Wraps app/core/serial_link.py + the DSP modules in Qt signals for the
UI. This is the ONLY file in the whole app where the pure-Python engine
(app/core/*) meets Qt.

THREADING MODEL — worth reading before touching this file:
SerialLink already runs its read loop on a dedicated background thread
and calls a plain callback synchronously from that thread. Rather than
relaying raw samples to the GUI thread and doing DSP work in a UI
timer (which is what the original dashboard did), this class does the
DSP work — noise reduction, pitch detection, classification — *inside
that same background-thread callback*, and only emits the lightweight
final results (a processed sample chunk, a note name, a class label)
as Qt signals. Qt's signal/slot system automatically detects that the
calling thread differs from a connected slot's thread and posts a
queued, thread-safe event — this is the same safe mechanism the
original app relied on for its one raw-sample signal; here it just
also covers the actual DSP results, so the GUI thread's job shrinks to
"paint what I'm told" rather than "read serial AND process AND paint."
This is what the brief's "background workers for DSP" means in
practice, not a cosmetic QThread wrapper that still blocks on the same
work.
"""

import time
import collections

import numpy as np
from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.core.serial_link import SerialLink
from app.core.noise_reduction import SpectralNoiseReducer
from app.core.pitch import PitchDetector
from app.core.classifier import SoundClassifier
from app.core.recorder import Recorder
from app.core.session_logger import SessionLogger
from app.config import (
    FFT_SIZE, CLASSIFY_WINDOW_SAMPLES, CLASS_INTERVAL_S,
)


class AudioEngine(QtCore.QObject):
    """One AudioEngine per serial connection. Constructing it does NOT
    open the port — call start() for that. Call stop() before letting
    it go out of scope so the background thread and the session log
    file both close cleanly."""

    # Live signals — connect UI to these, never poll from a UI timer
    samples_ready = pyqtSignal(np.ndarray)                # processed int16 waveform chunk
    pitch_ready = pyqtSignal(float, str, float)           # freq_hz, note, confidence
    classification_ready = pyqtSignal(str, float)         # label, confidence
    connection_changed = pyqtSignal(bool)
    recording_changed = pyqtSignal(bool)                  # fires immediately on toggle
    recording_saved = pyqtSignal(str)                     # fires once the WAV is written

    def __init__(self, port: str, baud: int, parent=None):
        super().__init__(parent)
        self.port = port
        self.baud = baud

        self.noise_reducer: SpectralNoiseReducer | None = None   # lazy — needs first chunk's size
        self.pitch_detector = PitchDetector()
        self.classifier = SoundClassifier()
        self.recorder = Recorder()
        self.session_logger = SessionLogger()

        self.noise_reduction_enabled = True

        self._pitch_buffer = collections.deque(maxlen=FFT_SIZE)
        self._class_buffer = collections.deque(maxlen=CLASSIFY_WINDOW_SAMPLES)
        self._last_class_time = 0.0

        self._current_note = "--"
        self._current_class = "-"

        # Lightweight, honest per-chunk processing time — feeds the Live
        # Workspace's "Latency" stat. Not a fake number: this is the
        # actual wall-clock time _handle_raw_chunk takes, averaged.
        self._process_times_ms = collections.deque(maxlen=60)

        self.serial_link = SerialLink(
            port, baud,
            on_samples=self._handle_raw_chunk,
            on_connection_changed=self._handle_connection_changed,
        )

    # ── lifecycle ────────────────────────────────────────────────
    def start(self):
        self.serial_link.start()

    def stop(self):
        self.serial_link.send_status(False)
        self.serial_link.stop()
        # Block until the background thread has genuinely exited --
        # including having already made any final on_connection_changed
        # callback -- before this method returns. Without this join, a
        # caller that tears down the AudioEngine right after calling
        # stop() can race the background thread's last callback call,
        # which then fires into a QObject whose C++ side is already
        # gone. readline() has a 1s timeout, so 2s leaves real margin.
        self.serial_link.join(timeout=2.0)
        if self.recorder.is_recording:
            self.recorder.stop()
        self.session_logger.close()

    @property
    def is_connected(self) -> bool:
        return self.serial_link.connected

    @property
    def avg_process_time_ms(self) -> float:
        if not self._process_times_ms:
            return 0.0
        return sum(self._process_times_ms) / len(self._process_times_ms)

    # ── actions the UI calls ─────────────────────────────────────
    def toggle_recording(self):
        if self.recorder.is_recording:
            path = self.recorder.stop()
            self.serial_link.send_recording(False)
            self.recording_changed.emit(False)
            if path:
                self.recording_saved.emit(path)
        else:
            self.recorder.start()
            self.serial_link.send_recording(True)
            self.recording_changed.emit(True)

    def set_noise_reduction_enabled(self, enabled: bool):
        self.noise_reduction_enabled = enabled

    def set_mode(self, mode: str):
        """mode: 'LIVE' | 'TUNER' | 'SONGID'. Resets pitch history on
        entering Tuner mode so a stale note from Live Workspace doesn't
        flash on screen for the first few frames."""
        self.serial_link.send_mode(mode)
        if mode == "TUNER":
            self.pitch_detector.reset()

    # ── callbacks — everything below runs on SerialLink's background
    #    thread, not the GUI thread ───────────────────────────────
    def _handle_raw_chunk(self, raw_chunk: np.ndarray):
        t_start = time.perf_counter()

        if self.noise_reducer is None:
            self.noise_reducer = SpectralNoiseReducer(hop=len(raw_chunk))

        if self.noise_reduction_enabled:
            processed = self.noise_reducer.process(raw_chunk)
        else:
            self.noise_reducer.process(raw_chunk)   # keep noise estimate warm regardless
            processed = raw_chunk.astype(np.float32)

        processed_i16 = np.clip(processed, -32768, 32767).astype(np.int16)

        self._pitch_buffer.extend(processed_i16.tolist())
        self._class_buffer.extend(processed_i16.tolist())

        if self.recorder.is_recording:
            self.recorder.write(processed_i16)

        self.samples_ready.emit(processed_i16)

        if len(self._pitch_buffer) >= FFT_SIZE:
            frame = np.array(self._pitch_buffer, dtype=np.float32)[-FFT_SIZE:]
            freq, note, conf = self.pitch_detector.detect(frame)
            if note != self._current_note:
                self._current_note = note
                self.serial_link.send_note(note)
                self.session_logger.log(note=note, note_conf=conf)
            self.pitch_ready.emit(freq, note, conf)

        now = time.time()
        if now - self._last_class_time >= CLASS_INTERVAL_S and len(self._class_buffer) > 0:
            self._last_class_time = now
            window = np.array(self._class_buffer, dtype=np.float32)
            label, conf = self.classifier.classify(window)
            if label != self._current_class:
                self._current_class = label
                self.serial_link.send_class(label)
                self.session_logger.log(sound=label, sound_conf=conf)
            self.classification_ready.emit(label, conf)

        self._process_times_ms.append((time.perf_counter() - t_start) * 1000.0)

    def _handle_connection_changed(self, connected: bool):
        self.connection_changed.emit(connected)
