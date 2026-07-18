"""
app/ui/pages/live_workspace.py
=================================
The Live Analysis tool: large waveform, FFT spectrum, waterfall, and a
full instrumentation strip (Peak Frequency, Dominant Frequency, Noise
Floor, Signal Strength, Latency, Classifier, CPU usage, Frame Rate).

Everything here is driven by AppState, not AudioEngine directly. This
page never computes DSP itself and never touches serial — it only
feeds raw samples into the visualization widgets (which do their own
FFT internally) and reads a handful of already-computed properties off
them for the stat strip. If the port is reconnected via Settings,
nothing here needs to change: AppState's signals survive across engine
swaps by design.
"""

import os
import time

import numpy as np
import psutil
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import FFT_SIZE, SAMPLE_RATE
from app.ui.theme import Colors, Spacing, Typography
from app.ui.widgets.cards import Card, StatTile
from app.ui.widgets.indicators import StatusPill, ToggleSwitch
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView
from app.ui.graphs.waterfall_view import WaterfallView

STATS_REFRESH_MS = 250


class LiveWorkspacePage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._process = psutil.Process(os.getpid())
        self._process.cpu_percent()   # prime the measurement (first real call is meaningless)

        self._build_ui()
        self._wire_app_state()

        self._stats_timer = QtCore.QTimer(self)
        self._stats_timer.timeout.connect(self._refresh_stats)
        self._stats_timer.start(STATS_REFRESH_MS)

        self._sync_connection_banner(app_state.is_connected)

    # ── UI construction ──────────────────────────────────────────
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        # Connection banner
        banner_row = QtWidgets.QHBoxLayout()
        self.connection_pill = StatusPill("Disconnected", variant="error")
        banner_row.addWidget(self.connection_pill)
        banner_row.addStretch(1)

        self.classifier_pill = StatusPill("--", variant="neutral")
        banner_row.addWidget(self.classifier_pill)

        self.noise_toggle_label = QtWidgets.QLabel("Noise Reduction")
        self.noise_toggle_label.setProperty("variant", "secondary")
        banner_row.addWidget(self.noise_toggle_label)
        self.noise_toggle = ToggleSwitch(checked=self.app_state.noise_reduction_enabled)
        self.noise_toggle.toggled.connect(self.app_state.set_noise_reduction_enabled)
        banner_row.addWidget(self.noise_toggle)

        self.record_button = QtWidgets.QPushButton("\u23fa  Record")
        self.record_button.setProperty("variant", "danger")
        self.record_button.clicked.connect(self.app_state.toggle_recording)
        banner_row.addWidget(self.record_button)

        root.addLayout(banner_row)

        # Waveform card
        wave_card = Card(hoverable=False)
        wave_title = QtWidgets.QLabel("WAVEFORM")
        wave_title.setProperty("variant", "h3")
        wave_card.content_layout().addWidget(wave_title)
        self.waveform_view = WaveformView(window_seconds=2.0, sample_rate=SAMPLE_RATE, fps=30)
        wave_card.content_layout().addWidget(self.waveform_view)
        root.addWidget(wave_card, stretch=3)

        # Spectrum card
        spec_card = Card(hoverable=False)
        spec_title = QtWidgets.QLabel("FFT SPECTRUM")
        spec_title.setProperty("variant", "h3")
        spec_card.content_layout().addWidget(spec_title)
        self.spectrum_view = SpectrumView(fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=30)
        spec_card.content_layout().addWidget(self.spectrum_view)
        root.addWidget(spec_card, stretch=3)

        # Waterfall card
        fall_card = Card(hoverable=False)
        fall_title = QtWidgets.QLabel("WATERFALL")
        fall_title.setProperty("variant", "h3")
        fall_card.content_layout().addWidget(fall_title)
        self.waterfall_view = WaterfallView(n_bins=256, history_rows=120, fps=20)
        fall_card.content_layout().addWidget(self.waterfall_view)
        root.addWidget(fall_card, stretch=3)

        # Stat strip
        stats_card = Card(hoverable=False)
        stats_grid = QtWidgets.QGridLayout()
        stats_grid.setSpacing(Spacing.md)
        stats_card.content_layout().addLayout(stats_grid)

        self.tile_peak = StatTile("Peak Frequency", unit="Hz", decimals=0, accent=Colors.viz_spectrum_peak)
        self.tile_dominant = StatTile("Dominant Frequency", unit="Hz", decimals=0, accent=Colors.viz_spectrum)
        self.tile_noise_floor = StatTile("Noise Floor", unit="dB", decimals=1)
        self.tile_signal = StatTile("Signal Strength", unit="dB", decimals=1, accent=Colors.viz_waveform)
        self.tile_latency = StatTile("Latency", unit="ms", decimals=2)
        self.tile_cpu = StatTile("CPU Usage", unit="%", decimals=1)
        self.tile_fps = StatTile("Frame Rate", unit="fps", decimals=0)

        tiles = [self.tile_peak, self.tile_dominant, self.tile_noise_floor,
                 self.tile_signal, self.tile_latency, self.tile_cpu, self.tile_fps]
        for i, tile in enumerate(tiles):
            stats_grid.addWidget(tile, i // 4, i % 4)

        root.addWidget(stats_card, stretch=0)

    # ── AppState wiring ──────────────────────────────────────────
    def _wire_app_state(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.class_changed.connect(self._on_class_changed)
        self.app_state.connection_changed.connect(self._sync_connection_banner)
        self.app_state.recording_changed.connect(self._on_recording_changed)
        self.app_state.noise_reduction_changed.connect(
            lambda enabled: self.noise_toggle.set_checked(enabled, emit=False))

    def _on_samples(self, chunk: np.ndarray):
        self.waveform_view.append_samples(chunk)
        recent = self.waveform_view.latest_samples(FFT_SIZE)
        self.spectrum_view.set_samples(recent)
        # Reuse the SAME FFT computation for the waterfall -- no second
        # FFT for the same data.
        self.waterfall_view.push_spectrum(self.spectrum_view.target_db_bins)

    def _on_class_changed(self, label: str, confidence: float):
        variant_map = {
            "Silence": "neutral", "Speech": "good", "Music": "good",
            "Clap": "warn", "Drums": "warn", "Unknown": "neutral",
        }
        self.classifier_pill.set_state(f"{label} \u00b7 {confidence*100:.0f}%",
                                        variant_map.get(label, "neutral"))

    def _on_recording_changed(self, recording: bool):
        self.record_button.setText("\u23f9  Stop" if recording else "\u23fa  Record")

    def _sync_connection_banner(self, connected: bool):
        if connected:
            self.connection_pill.set_state("Connected", "good", pulsing=False)
        else:
            self.connection_pill.set_state("Disconnected", "error", pulsing=False)

    # ── periodic stat refresh (decoupled from the 30fps visual timers) ──
    def _refresh_stats(self):
        self.tile_peak.set_value(self.spectrum_view.peak_frequency_hz)
        self.tile_dominant.set_value(self.spectrum_view.dominant_frequency_hz)
        self.tile_noise_floor.set_value(self.spectrum_view.noise_floor_db)
        self.tile_signal.set_value(self.waveform_view.current_level_db)
        self.tile_fps.set_value(self.waveform_view.measured_fps)

        engine = self.app_state.engine
        latency_ms = engine.avg_process_time_ms if engine is not None else 0.0
        self.tile_latency.set_value(latency_ms)

        cpu_pct = self._process.cpu_percent()
        self.tile_cpu.set_value(cpu_pct)

    # ── page lifecycle: tell the OLED (once the firmware supports it)
    #    which mode is active whenever this page becomes visible ──────
    def showEvent(self, event):
        super().showEvent(event)
        self.app_state.set_mode("LIVE")
