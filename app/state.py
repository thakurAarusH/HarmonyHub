import collections
import time

from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.workers.audio_engine import AudioEngine, DEMO_PORT
from app.workers.song_identifier import SongIdentifier
from app.config import (
    DEFAULT_SERIAL_PORT, DEFAULT_BAUD_RATE, REFERENCE_PITCH_HZ,
    SERIAL_CHUNK_SAMPLES, SAMPLE_RATE, APP_NAME,
)


class AppState(QtCore.QObject):
    #engine lifecycle
    engine_connecting = pyqtSignal()
    engine_ready = pyqtSignal()
    engine_lost = pyqtSignal()

    #live values - mirror AudioEngine's signals, survive reconnects
    connection_changed = pyqtSignal(bool)
    samples_ready = pyqtSignal(object)
    pitch_changed = pyqtSignal(float, str, float, float)   # freq, note, confidence, cents
    class_changed = pyqtSignal(str, float)
    recording_changed = pyqtSignal(bool)
    recording_saved = pyqtSignal(str)
    firmware_info_changed = pyqtSignal(str)

    #settings changes - pages that render differently listen here
    noise_reduction_changed = pyqtSignal(bool)
    reference_pitch_changed = pyqtSignal(float)
    logging_enabled_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine: AudioEngine | None = None
        self.settings = QtCore.QSettings(APP_NAME, APP_NAME)

        s = self.settings
        self.serial_port = s.value("serial_port", DEFAULT_SERIAL_PORT, type=str)
        self.baud_rate = s.value("baud_rate", DEFAULT_BAUD_RATE, type=int)
        self.noise_reduction_enabled = s.value("noise_reduction", True, type=bool)
        self.reference_pitch_hz = s.value("reference_pitch", REFERENCE_PITCH_HZ, type=float)
        self.logging_enabled = s.value("logging", True, type=bool)
        self.tuner_instrument = s.value("tuner_instrument", "Chromatic", type=str)

        # one shared library for the Song ID and Recordings pages
        self.song_identifier = SongIdentifier(parent=self)

        # cached current values - pages that just opened read these directly
        self.is_connected = False
        self.firmware_info = ""
        self.mic_raw_peak = None          # None until firmware >= 2.0.1 reports it
        self.current_note = "--"
        self.current_freq = 0.0
        self.current_cents = 0.0
        self.current_pitch_confidence = 0.0
        self.current_class = "-"
        self.current_class_confidence = 0.0

        self._delivery_ms = collections.deque(maxlen=60)

    # engine lifecycle
    def connect_engine(self, port: str = None, baud: int = None):
        self.disconnect_engine()

        self.serial_port = port or self.serial_port
        self.baud_rate = baud or self.baud_rate
        if self.serial_port != DEMO_PORT:
            self.settings.setValue("serial_port", self.serial_port)
            self.settings.setValue("baud_rate", self.baud_rate)

        self.engine_connecting.emit()

        engine = AudioEngine(self.serial_port, self.baud_rate, self.reference_pitch_hz)
        engine.samples_ready.connect(self._on_samples)
        engine.pitch_ready.connect(self._on_pitch)
        engine.classification_ready.connect(self._on_classification)
        engine.connection_changed.connect(self._on_connection_changed)
        engine.info_received.connect(self._on_info)
        engine.recording_changed.connect(self.recording_changed)
        engine.recording_saved.connect(self.recording_saved)

        engine.set_noise_reduction_enabled(self.noise_reduction_enabled)
        engine.set_logging_enabled(self.logging_enabled)

        self.engine = engine
        self.engine.start()
        self.engine_ready.emit()

    def disconnect_engine(self):
        if self.engine is None:
            return
        engine, self.engine = self.engine, None
        was_recording = engine.recorder.is_recording
        engine.stop()     # joins the thread; may emit recording_saved
        try:
            engine.samples_ready.disconnect(self._on_samples)
            engine.pitch_ready.disconnect(self._on_pitch)
            engine.classification_ready.disconnect(self._on_classification)
            engine.connection_changed.disconnect(self._on_connection_changed)
            engine.info_received.disconnect(self._on_info)
            engine.recording_changed.disconnect(self.recording_changed)
            engine.recording_saved.disconnect(self.recording_saved)
        except TypeError:
            pass
        if was_recording:
            self.recording_changed.emit(False)
        if self.is_connected:
            self.is_connected = False
            self.connection_changed.emit(False)
        self.firmware_info = ""
        self.mic_raw_peak = None
        self.firmware_info_changed.emit("")
        self.engine_lost.emit()

    @property
    def is_demo(self) -> bool:
        return self.engine is not None and self.engine.is_demo

    @property
    def is_recording(self) -> bool:
        return self.engine is not None and self.engine.recorder.is_recording

    @property
    def recording_elapsed_s(self) -> float:
        return self.engine.recorder.elapsed_seconds if self.engine is not None else 0.0

    def latency_ms(self) -> float:
        """Audio-in to on-screen estimate: one chunk of buffering + DSP time
        + the hop from the audio thread to the GUI thread."""
        if self.engine is None or not self.is_connected:
            return 0.0
        chunk_ms = SERIAL_CHUNK_SAMPLES / SAMPLE_RATE * 1000.0
        delivery = sum(self._delivery_ms) / len(self._delivery_ms) if self._delivery_ms else 0.0
        return chunk_ms + self.engine.avg_process_time_ms + delivery

    def connection_details(self) -> dict:
        e = self.engine
        if e is None:
            return {"state": "Disconnected", "port": "-", "protocol": "-",
                    "error": "", "samples": 0, "bad_frames": 0}
        src = e.source
        if self.is_connected:
            state = "Demo signal" if e.is_demo else "Streaming"
        elif getattr(src, "ser", None) is not None:
            state = "Port open, waiting for audio"
        else:
            state = "Searching for ESP32"
        return {"state": state, "port": src.port or "-", "protocol": src.protocol,
                "error": src.last_error, "samples": src.samples_received,
                "bad_frames": src.bad_frames}

    def toggle_recording(self):
        if self.engine is not None:
            self.engine.toggle_recording()

    def set_mode(self, mode: str):
        if self.engine is not None:
            self.engine.set_mode(mode)

    def send_song_status(self, status: str, title: str = ""):
        if self.engine is not None:
            self.engine.send_song_status(status, title)

    def set_noise_reduction_enabled(self, enabled: bool):
        self.noise_reduction_enabled = enabled
        self.settings.setValue("noise_reduction", enabled)
        if self.engine is not None:
            self.engine.set_noise_reduction_enabled(enabled)
        self.noise_reduction_changed.emit(enabled)

    def set_reference_pitch(self, hz: float):
        if abs(hz - self.reference_pitch_hz) < 1e-6:
            return
        self.reference_pitch_hz = hz
        self.settings.setValue("reference_pitch", hz)
        if self.engine is not None:
            self.engine.set_reference_pitch(hz)
        self.reference_pitch_changed.emit(hz)

    def set_logging_enabled(self, enabled: bool):
        self.logging_enabled = enabled
        self.settings.setValue("logging", enabled)
        if self.engine is not None:
            self.engine.set_logging_enabled(enabled)
        self.logging_enabled_changed.emit(enabled)

    def set_tuner_instrument(self, name: str):
        self.tuner_instrument = name
        self.settings.setValue("tuner_instrument", name)

    # ── internal relays: engine signal -> cached value + own signal
    def _on_samples(self, chunk):
        if self.engine is not None and self.engine.last_emit_perf:
            self._delivery_ms.append((time.perf_counter() - self.engine.last_emit_perf) * 1000.0)
        self.samples_ready.emit(chunk)

    def _on_pitch(self, freq, note, conf, cents):
        self.current_freq = freq
        self.current_note = note
        self.current_pitch_confidence = conf
        self.current_cents = cents
        self.pitch_changed.emit(freq, note, conf, cents)

    def _on_classification(self, label, conf):
        self.current_class = label
        self.current_class_confidence = conf
        self.class_changed.emit(label, conf)

    def _on_connection_changed(self, connected):
        self.is_connected = connected
        self.connection_changed.emit(connected)

    def _on_info(self, text: str):
        if text.startswith("STAT"):
            # firmware heartbeat: "STAT raw_peak=<loudest raw I2S word last second>"
            for part in text.split()[1:]:
                key, _, value = part.partition("=")
                if key == "raw_peak" and value.lstrip("-").isdigit():
                    self.mic_raw_peak = int(value)
            return
        self.firmware_info = text
        self.firmware_info_changed.emit(text)
