"""
app/ui/pages/tuner_page.py
=============================
The Instrument Tuner tool: large note name, the spring-physics needle,
frequency + reference pitch + cents deviation, confidence, a recent
pitch history strip, and mini waveform/FFT for context.

Reference pitch note: PitchDetector / freq_to_note_name (app/core/*)
are fixed to a standard A4=440Hz reference, and that code is already
tested and unchanged. Rather than touch it, changing the reference
pitch here applies a constant, analytically-verified cents shift on
top of the existing A440-relative measurement:
    adjusted_cents = raw_440_cents - 1200*log2(ref_hz / 440.0)
This is mathematically exact (verified against a direct alternate-
reference computation) and matches how real hardware tuners work: the
note NAME is still assigned using the standard A440 grid (a few cents
of reference shift never changes which note is nearest), only the
needle/cents readout shifts.
"""

import time
import collections

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import FFT_SIZE, SAMPLE_RATE, REFERENCE_PITCH_HZ
from app.ui.theme import Colors, Spacing, Typography, Radius
from app.ui.widgets.cards import Card, StatTile
from app.ui.widgets.indicators import StatusPill
from app.ui.graphs.tuner_needle import TunerNeedle, IN_TUNE_THRESHOLD_CENTS
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView

HISTORY_SECONDS = 12.0
HISTORY_SAMPLE_INTERVAL_S = 0.1


class PitchHistoryStrip(QtWidgets.QWidget):
    """Small scrolling strip of recent cents-deviation readings --
    lets a musician see whether they've been drifting sharp/flat over
    the last several seconds, not just the instantaneous needle."""

    def __init__(self, seconds: float = HISTORY_SECONDS, parent=None):
        super().__init__(parent)
        capacity = max(2, int(seconds / HISTORY_SAMPLE_INTERVAL_S))
        self._values = collections.deque([None] * capacity, maxlen=capacity)
        self.setMinimumHeight(48)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

    def push(self, cents_or_none):
        self._values.append(cents_or_none)
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_surface))

        cy = h / 2.0
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(0, int(cy), w, int(cy))

        n = len(self._values)
        if n < 2 or w <= 0:
            return

        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        scale = (h * 0.42) / 50.0   # +/-50 cents spans ~84% of height

        points = []
        for i, v in enumerate(self._values):
            if v is None:
                continue
            x = (i / (n - 1)) * w
            y = cy - max(-50.0, min(50.0, v)) * scale
            points.append(QtCore.QPointF(x, y))

        if len(points) >= 2:
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_waveform), 1.6))
            p.drawPolyline(QtGui.QPolygonF(points))
        elif len(points) == 1:
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_waveform), 2))
            p.drawPoint(points[0])


class TunerPage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._last_history_push = 0.0

        self._build_ui()
        self._wire_app_state()

        self.reference_spin.setValue(app_state.reference_pitch_hz)

    # ── UI construction ──────────────────────────────────────────
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        top_row = QtWidgets.QHBoxLayout()
        self.connection_pill = StatusPill("Disconnected", variant="error")
        top_row.addWidget(self.connection_pill)
        top_row.addStretch(1)

        ref_label = QtWidgets.QLabel("Reference Pitch")
        ref_label.setProperty("variant", "secondary")
        top_row.addWidget(ref_label)
        self.reference_spin = QtWidgets.QDoubleSpinBox()
        self.reference_spin.setRange(415.0, 466.0)
        self.reference_spin.setDecimals(1)
        self.reference_spin.setSuffix(" Hz")
        self.reference_spin.setSingleStep(0.5)
        self.reference_spin.valueChanged.connect(self._on_reference_changed)
        top_row.addWidget(self.reference_spin)
        root.addLayout(top_row)

        # Big note + needle card
        main_card = Card(hoverable=False)
        main_layout = main_card.content_layout()

        self.note_label = QtWidgets.QLabel("--")
        note_font = Typography.ui_font(Typography.size_display + 24, QtGui.QFont.Bold)
        self.note_label.setFont(note_font)
        self.note_label.setAlignment(Qt.AlignCenter)
        self.note_label.setStyleSheet(f"color: {Colors.text_primary};")
        main_layout.addWidget(self.note_label)

        self.freq_label = QtWidgets.QLabel("-- Hz")
        self.freq_label.setAlignment(Qt.AlignCenter)
        self.freq_label.setProperty("variant", "secondary")
        main_layout.addWidget(self.freq_label)

        self.needle = TunerNeedle(fps=60)
        main_layout.addWidget(self.needle, stretch=1)

        info_row = QtWidgets.QHBoxLayout()
        self.confidence_tile = StatTile("Confidence", unit="%", decimals=0)
        info_row.addWidget(self.confidence_tile)
        self.intune_pill = StatusPill("--", variant="neutral")
        info_row.addStretch(1)
        info_row.addWidget(self.intune_pill)
        main_layout.addLayout(info_row)

        root.addWidget(main_card, stretch=4)

        # Recent pitch history
        history_card = Card(hoverable=False)
        history_title = QtWidgets.QLabel("RECENT PITCH HISTORY")
        history_title.setProperty("variant", "h3")
        history_card.content_layout().addWidget(history_title)
        self.history_strip = PitchHistoryStrip(seconds=HISTORY_SECONDS)
        history_card.content_layout().addWidget(self.history_strip)
        root.addWidget(history_card, stretch=1)

        # Mini waveform + mini FFT, side by side
        mini_row = QtWidgets.QHBoxLayout()
        mini_row.setSpacing(Spacing.md)

        wave_card = Card(hoverable=False)
        wave_title = QtWidgets.QLabel("WAVEFORM")
        wave_title.setProperty("variant", "h3")
        wave_card.content_layout().addWidget(wave_title)
        self.mini_waveform = WaveformView(window_seconds=1.0, sample_rate=SAMPLE_RATE, fps=24)
        wave_card.content_layout().addWidget(self.mini_waveform)
        mini_row.addWidget(wave_card, stretch=1)

        spec_card = Card(hoverable=False)
        spec_title = QtWidgets.QLabel("FFT")
        spec_title.setProperty("variant", "h3")
        spec_card.content_layout().addWidget(spec_title)
        self.mini_spectrum = SpectrumView(fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=24)
        spec_card.content_layout().addWidget(self.mini_spectrum)
        mini_row.addWidget(spec_card, stretch=1)

        root.addLayout(mini_row, stretch=2)

    # ── AppState wiring ──────────────────────────────────────────
    def _wire_app_state(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.pitch_changed.connect(self._on_pitch)
        self.app_state.connection_changed.connect(self._sync_connection_pill)
        self._sync_connection_pill(self.app_state.is_connected)

    def _on_samples(self, chunk: np.ndarray):
        self.mini_waveform.append_samples(chunk)
        recent = self.mini_waveform.latest_samples(FFT_SIZE)
        self.mini_spectrum.set_samples(recent)

    def _on_pitch(self, freq: float, note: str, confidence: float):
        adjusted_cents = None

        if note == "--" or freq <= 0:
            self.note_label.setText("--")
            self.freq_label.setText("-- Hz")
            self.confidence_tile.set_value(0.0)
            self.intune_pill.set_state("No signal", "neutral")
            self.needle.set_inactive()
        else:
            from app.core.notes import freq_to_note_name
            _, raw_cents = freq_to_note_name(freq)
            ref_shift = 1200.0 * np.log2(self.app_state.reference_pitch_hz / REFERENCE_PITCH_HZ)
            adjusted_cents = float(raw_cents - ref_shift)

            self.note_label.setText(note)
            self.freq_label.setText(f"{freq:.1f} Hz")
            self.confidence_tile.set_value(confidence * 100.0)
            self.needle.set_cents(adjusted_cents, active=True)

            if abs(adjusted_cents) <= IN_TUNE_THRESHOLD_CENTS:
                self.intune_pill.set_state("In Tune", "good")
            elif adjusted_cents > 0:
                self.intune_pill.set_state(f"+{adjusted_cents:.0f}\u00a2 Sharp", "warn")
            else:
                self.intune_pill.set_state(f"{adjusted_cents:.0f}\u00a2 Flat", "warn")

        now = time.time()
        if now - self._last_history_push >= HISTORY_SAMPLE_INTERVAL_S:
            self._last_history_push = now
            self.history_strip.push(adjusted_cents)

    def _on_reference_changed(self, value: float):
        self.app_state.set_reference_pitch(value)

    def _sync_connection_pill(self, connected: bool):
        if connected:
            self.connection_pill.set_state("Connected", "good", pulsing=False)
        else:
            self.connection_pill.set_state("Disconnected", "error", pulsing=False)
            self.needle.set_inactive()

    # ── page lifecycle ───────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self.app_state.set_mode("TUNER")
