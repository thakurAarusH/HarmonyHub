from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.workers.audio_engine import AudioEngine
from app.config import DEFAULT_SERIAL_PORT, DEFAULT_BAUD_RATE, REFERENCE_PITCH_HZ


class AppState(QtCore.QObject):
    #engine lifecycle
    engine_connecting = pyqtSignal()
    engine_ready = pyqtSignal()      
    engine_lost = pyqtSignal()       

    #live values-mirror AudioEngines signals, survive reconnects
    connection_changed = pyqtSignal(bool)
    samples_ready = pyqtSignal(object)              
    pitch_changed = pyqtSignal(float, str, float)   
    class_changed = pyqtSignal(str, float)
    recording_changed = pyqtSignal(bool)
    recording_saved = pyqtSignal(str)

    #settings changes-pages that render differently listen here
    noise_reduction_changed = pyqtSignal(bool)
    reference_pitch_changed = pyqtSignal(float)
    logging_enabled_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine: AudioEngine | None = None

        # settings-defaults from config, overridable via the Settings page
        self.serial_port = DEFAULT_SERIAL_PORT
        self.baud_rate = DEFAULT_BAUD_RATE
        self.noise_reduction_enabled = True
        self.reference_pitch_hz = REFERENCE_PITCH_HZ
        self.logging_enabled = True

        # cached current values-read these directly, no need to wait and for the next signal if a page just opened
        self.is_connected = False
        self.current_note = "--"
        self.current_freq = 0.0
        self.current_pitch_confidence = 0.0
        self.current_class = "-"
        self.current_class_confidence = 0.0

    # engine lifecycle
    def connect_engine(self, port: str = None, baud: int = None):
        self.disconnect_engine()

        self.serial_port = port or self.serial_port
        self.baud_rate = baud or self.baud_rate

        self.engine_connecting.emit()

        engine = AudioEngine(self.serial_port, self.baud_rate)
        engine.samples_ready.connect(self._on_samples)
        engine.pitch_ready.connect(self._on_pitch)
        engine.classification_ready.connect(self._on_classification)
        engine.connection_changed.connect(self._on_connection_changed)
        engine.recording_changed.connect(self.recording_changed)
        engine.recording_saved.connect(self.recording_saved)

        engine.set_noise_reduction_enabled(self.noise_reduction_enabled)

        self.engine = engine
        self.engine.start()
        self.engine_ready.emit()

    def disconnect_engine(self):
        if self.engine is not None:
            
            try:
                self.engine.samples_ready.disconnect(self._on_samples)
                self.engine.pitch_ready.disconnect(self._on_pitch)
                self.engine.classification_ready.disconnect(self._on_classification)
                self.engine.connection_changed.disconnect(self._on_connection_changed)
                self.engine.recording_changed.disconnect(self.recording_changed)
                self.engine.recording_saved.disconnect(self.recording_saved)
            except TypeError:
                pass   
            self.engine.stop()
            self.engine = None
            if self.is_connected:
                self.is_connected = False
                self.connection_changed.emit(False)
            self.engine_lost.emit()

  
    def toggle_recording(self):
        if self.engine is not None:
            self.engine.toggle_recording()

    def set_mode(self, mode: str):
        if self.engine is not None:
            self.engine.set_mode(mode)

    def set_noise_reduction_enabled(self, enabled: bool):
        self.noise_reduction_enabled = enabled
        if self.engine is not None:
            self.engine.set_noise_reduction_enabled(enabled)
        self.noise_reduction_changed.emit(enabled)

    def set_reference_pitch(self, hz: float):
        self.reference_pitch_hz = hz
        self.reference_pitch_changed.emit(hz)

    def set_logging_enabled(self, enabled: bool):
        self.logging_enabled = enabled
        self.logging_enabled_changed.emit(enabled)

    # ── internal relays: engine signal -> cached value + own signal -yayyyy
    def _on_samples(self, chunk):
        self.samples_ready.emit(chunk)

    def _on_pitch(self, freq, note, conf):
        self.current_freq = freq
        self.current_note = note
        self.current_pitch_confidence = conf
        self.pitch_changed.emit(freq, note, conf)

    def _on_classification(self, label, conf):
        self.current_class = label
        self.current_class_confidence = conf
        self.class_changed.emit(label, conf)

    def _on_connection_changed(self, connected):
        self.is_connected = connected
        self.connection_changed.emit(connected)
