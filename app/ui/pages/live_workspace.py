import os

import numpy as np
import psutil
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import FFT_SIZE, SAMPLE_RATE, WATERFALL_HISTORY_ROWS
from app.ui.theme import Colors, Spacing
from app.ui.widgets.cards import Card, StatTile, SectionCard
from app.ui.widgets.indicators import StatusPill, ToggleSwitch
from app.ui.widgets.connection_pill import ConnectionPill
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView
from app.ui.graphs.waterfall_view import WaterfallView

STATS_REFRESH_MS = 250

CLASS_VARIANTS = {
    "Silence": "neutral", "Speech": "good", "Music": "good",
    "Clap": "warn", "Drums": "warn", "Unknown": "neutral",
}


class NoteTile(QtWidgets.QWidget):
    """Big current-note readout with frequency underneath."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._note = "--"
        self._freq = 0.0
        self.setMinimumSize(110, 58)

    def set_pitch(self, note: str, freq: float):
        if note != self._note or abs(freq - self._freq) > 0.5:
            self._note, self._freq = note, freq
            self.update()

    def paintEvent(self, event):
        from app.ui.theme import Typography
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(QtGui.QColor(Colors.text_tertiary))
        p.setFont(Typography.ui_font(Typography.size_micro + 1, QtGui.QFont.DemiBold))
        p.drawText(QtCore.QRectF(0, 0, self.width(), 16), Qt.AlignLeft, "NOTE")
        active = self._note != "--"
        p.setPen(QtGui.QColor(Colors.text_primary if active else Colors.text_disabled))
        p.setFont(Typography.mono_font(22, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(0, 18, self.width(), 32), Qt.AlignLeft | Qt.AlignVCenter, self._note)
        if active:
            fm = QtGui.QFontMetrics(p.font())
            x = fm.horizontalAdvance(self._note) + 8
            p.setPen(QtGui.QColor(Colors.text_tertiary))
            p.setFont(Typography.mono_font(Typography.size_small))
            p.drawText(QtCore.QRectF(x, 18, self.width() - x, 32), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{self._freq:.1f} Hz")


class LiveWorkspacePage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._process = psutil.Process(os.getpid())
        self._process.cpu_percent()

        self._build_ui()
        self._wire_app_state()

        self._stats_timer = QtCore.QTimer(self)
        self._stats_timer.timeout.connect(self._refresh_stats)
        self._stats_timer.start(STATS_REFRESH_MS)

    # UI construction
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        banner_row = QtWidgets.QHBoxLayout()
        banner_row.setSpacing(Spacing.sm)
        banner_row.addWidget(ConnectionPill(self.app_state))
        self.classifier_pill = StatusPill("Sound · --", variant="neutral")
        self.classifier_pill.setToolTip("Rule-based sound classifier (RMS, onsets, ZCR, flatness)")
        banner_row.addWidget(self.classifier_pill)
        banner_row.addStretch(1)

        nr_label = QtWidgets.QLabel("Noise reduction")
        nr_label.setProperty("variant", "secondary")
        banner_row.addWidget(nr_label)
        self.noise_toggle = ToggleSwitch(checked=self.app_state.noise_reduction_enabled)
        self.noise_toggle.setToolTip("Spectral subtraction: learns the background hiss during quiet moments")
        self.noise_toggle.toggled.connect(self.app_state.set_noise_reduction_enabled)
        banner_row.addWidget(self.noise_toggle)
        banner_row.addSpacing(Spacing.sm)

        self.record_button = QtWidgets.QPushButton("⏺  Record")
        self.record_button.setProperty("variant", "danger")
        self.record_button.setToolTip("Record the processed audio to a WAV file (Ctrl+R)")
        self.record_button.setMinimumWidth(128)
        self.record_button.clicked.connect(self.app_state.toggle_recording)
        banner_row.addWidget(self.record_button)
        root.addLayout(banner_row)

        # Waveform
        wave_card = SectionCard("Waveform · 2 s")
        self.waveform_view = WaveformView(window_seconds=2.0, sample_rate=SAMPLE_RATE, fps=60)
        wave_card.add(self.waveform_view, 1)
        root.addWidget(wave_card, stretch=2)

        # Spectrum + waterfall side by side, same log-frequency axis
        mid_row = QtWidgets.QHBoxLayout()
        mid_row.setSpacing(Spacing.md)
        spec_card = SectionCard("Spectrum")
        self.spectrum_view = SpectrumView(self.waveform_view.latest_samples,
                                          fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=40)
        spec_card.add(self.spectrum_view, 1)
        mid_row.addWidget(spec_card, stretch=1)

        fall_card = SectionCard("Waterfall")
        self.waterfall_view = WaterfallView(self.spectrum_view.freqs,
                                            history_rows=WATERFALL_HISTORY_ROWS)
        self.spectrum_view.frame_listeners.append(self.waterfall_view.push_spectrum)
        fall_card.add(self.waterfall_view, 1)
        mid_row.addWidget(fall_card, stretch=1)
        root.addLayout(mid_row, stretch=3)

        # Stats
        stats_card = Card(hoverable=False)
        stats_row = QtWidgets.QHBoxLayout()
        stats_row.setSpacing(Spacing.lg)
        stats_card.content_layout().addLayout(stats_row)

        self.note_tile = NoteTile()
        self.tile_signal = StatTile("Level", unit="dBFS", decimals=1, accent=Colors.viz_waveform)
        self.tile_dominant = StatTile("Dominant", unit="Hz", decimals=0, accent=Colors.viz_spectrum_peak)
        self.tile_noise_floor = StatTile("Noise floor", unit="dB", decimals=1)
        self.tile_latency = StatTile("Latency", unit="ms", decimals=1, accent=Colors.status_good)
        self.tile_latency.setToolTip("Chunk buffering + DSP time + hand-off to the UI thread")
        self.tile_cpu = StatTile("CPU", unit="%", decimals=0)

        for tile in (self.note_tile, self.tile_signal, self.tile_dominant,
                     self.tile_noise_floor, self.tile_latency, self.tile_cpu):
            stats_row.addWidget(tile, 1)
        root.addWidget(stats_card, stretch=0)

    def _wire_app_state(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.class_changed.connect(self._on_class_changed)
        self.app_state.pitch_changed.connect(self._on_pitch)
        self.app_state.recording_changed.connect(self._on_recording_changed)
        self.app_state.engine_lost.connect(self._on_engine_lost)
        self.app_state.noise_reduction_changed.connect(
            lambda enabled: self.noise_toggle.set_checked(enabled, emit=False))

    def _on_samples(self, chunk: np.ndarray):
        # cheap ring-buffer copy; the FFT runs on the spectrum's own frame tick
        self.waveform_view.append_samples(chunk)

    def _on_pitch(self, freq, note, conf, cents):
        self.note_tile.set_pitch(note, freq)

    def _on_class_changed(self, label: str, confidence: float):
        self.classifier_pill.set_state(f"{label} · {confidence*100:.0f}%",
                                       CLASS_VARIANTS.get(label, "neutral"))

    def _on_recording_changed(self, recording: bool):
        if not recording:
            self.record_button.setText("⏺  Record")

    def _on_engine_lost(self):
        self.waveform_view.clear()
        self.spectrum_view.reset()
        self.waterfall_view.clear()
        self.note_tile.set_pitch("--", 0.0)
        self.classifier_pill.set_state("Sound · --", "neutral")

    def _refresh_stats(self):
        if not self.isVisible():
            return
        state = self.app_state
        if state.is_recording:
            secs = int(state.recording_elapsed_s)
            self.record_button.setText(f"⏹  Stop · {secs // 60:02d}:{secs % 60:02d}")
        self.tile_dominant.set_value(self.spectrum_view.dominant_frequency_hz)
        self.tile_noise_floor.set_value(self.spectrum_view.noise_floor_db)
        self.tile_signal.set_value(self.waveform_view.current_level_db)
        self.tile_latency.set_value(state.latency_ms())
        self.tile_cpu.set_value(self._process.cpu_percent())

    def showEvent(self, event):
        super().showEvent(event)
        self.app_state.set_mode("LIVE")
