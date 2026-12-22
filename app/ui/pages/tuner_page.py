

import time
import collections

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import FFT_SIZE, SAMPLE_RATE
from app.core.notes import note_name_to_freq, cents_between
from app.ui.theme import Colors, Spacing, Typography
from app.ui.widgets.cards import Card, StatTile, SectionCard
from app.ui.widgets.indicators import StatusPill
from app.ui.widgets.connection_pill import ConnectionPill
from app.ui.graphs.tuner_needle import TunerNeedle, IN_TUNE_THRESHOLD_CENTS
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView

HISTORY_SECONDS = 12.0
HISTORY_SAMPLE_INTERVAL_S = 0.05

INSTRUMENTS = {
    "Chromatic": [],
    "Guitar (standard)": ["E2", "A2", "D3", "G3", "B3", "E4"],
    "Guitar (drop D)": ["D2", "A2", "D3", "G3", "B3", "E4"],
    "Bass (4-string)": ["E1", "A1", "D2", "G2"],
    "Ukulele": ["G4", "C4", "E4", "A4"],
    "Violin": ["G3", "D4", "A4", "E5"],
}


class StringChips(QtWidgets.QWidget):
    """Row of target strings; the one being tuned lights up."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._notes = []
        self._active = -1
        self._in_tune = False
        self.setFixedHeight(40)

    def set_notes(self, notes):
        self._notes = list(notes)
        self._active = -1
        self.setVisible(bool(notes))
        self.update()

    def set_active(self, index: int, in_tune: bool):
        if index != self._active or in_tune != self._in_tune:
            self._active, self._in_tune = index, in_tune
            self.update()

    def paintEvent(self, event):
        if not self._notes:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        n = len(self._notes)
        chip_w, gap = 56, 10
        total = n * chip_w + (n - 1) * gap
        x = (self.width() - total) / 2
        p.setFont(Typography.mono_font(Typography.size_body, QtGui.QFont.DemiBold))
        for i, note in enumerate(self._notes):
            rect = QtCore.QRectF(x + i * (chip_w + gap), 4, chip_w, 32)
            active = i == self._active
            if active:
                color = Colors.status_good if self._in_tune else Colors.accent
                p.setPen(Qt.NoPen)
                p.setBrush(QtGui.QColor(color))
                p.drawRoundedRect(rect, 16, 16)
                p.setPen(QtGui.QColor(Colors.text_on_accent))
            else:
                p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_default), 1))
                p.setBrush(QtGui.QColor(Colors.bg_base))
                p.drawRoundedRect(rect, 16, 16)
                p.setPen(QtGui.QColor(Colors.text_secondary))
            p.drawText(rect, Qt.AlignCenter, note)


class PitchHistoryStrip(QtWidgets.QWidget):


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
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))

        cy = h / 2.0
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(0, int(cy), w, int(cy))

        n = len(self._values)
        if n < 2 or w <= 0:
            return

        scale = (h * 0.42) / 50.0   # +/-50 cents spans ~84% of height
        band = IN_TUNE_THRESHOLD_CENTS * scale
        tint = QtGui.QColor(Colors.status_good)
        tint.setAlphaF(0.08)
        p.fillRect(QtCore.QRectF(0, cy - band, w, band * 2), tint)

        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_waveform), 1.6))
        segment = []
        for i, v in enumerate(list(self._values) + [None]):
            if v is None:
                if len(segment) >= 2:
                    p.drawPolyline(QtGui.QPolygonF(segment))
                elif len(segment) == 1:
                    p.drawPoint(segment[0])
                segment = []
                continue
            x = (i / (n - 1)) * w
            y = cy - max(-50.0, min(50.0, v)) * scale
            segment.append(QtCore.QPointF(x, y))


class TunerPage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._last_history_push = 0.0

        self._build_ui()
        self._wire_app_state()

        self.reference_spin.setValue(app_state.reference_pitch_hz)
        idx = self.instrument_combo.findText(app_state.tuner_instrument)
        self.instrument_combo.setCurrentIndex(max(0, idx))
        self._on_instrument_changed(self.instrument_combo.currentText())

    # ── UI construction ──────────────────────────────────────────
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        top_row = QtWidgets.QHBoxLayout()
        top_row.setSpacing(Spacing.sm)
        top_row.addWidget(ConnectionPill(self.app_state))
        top_row.addStretch(1)

        inst_label = QtWidgets.QLabel("Instrument")
        inst_label.setProperty("variant", "secondary")
        top_row.addWidget(inst_label)
        self.instrument_combo = QtWidgets.QComboBox()
        self.instrument_combo.addItems(list(INSTRUMENTS))
        self.instrument_combo.currentTextChanged.connect(self._on_instrument_changed)
        top_row.addWidget(self.instrument_combo)
        top_row.addSpacing(Spacing.sm)

        ref_label = QtWidgets.QLabel("A4 =")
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
        self._set_note_color(Colors.text_disabled)
        main_layout.addWidget(self.note_label)

        self.freq_label = QtWidgets.QLabel("-- Hz")
        self.freq_label.setAlignment(Qt.AlignCenter)
        self.freq_label.setProperty("variant", "secondary")
        main_layout.addWidget(self.freq_label)

        self.string_chips = StringChips()
        main_layout.addWidget(self.string_chips)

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
        history_card = SectionCard("Tuning history · cents, last 12 s")
        self.history_strip = PitchHistoryStrip(seconds=HISTORY_SECONDS)
        history_card.add(self.history_strip, 1)
        root.addWidget(history_card, stretch=1)

        # Mini waveform + mini FFT, side by side
        mini_row = QtWidgets.QHBoxLayout()
        mini_row.setSpacing(Spacing.md)

        wave_card = SectionCard("Waveform")
        self.mini_waveform = WaveformView(window_seconds=0.05, sample_rate=SAMPLE_RATE, fps=30,
                                          autoscale=True)
        wave_card.add(self.mini_waveform, 1)
        mini_row.addWidget(wave_card, stretch=1)

        spec_card = SectionCard("Spectrum")
        self._spec_source = WaveformView(window_seconds=FFT_SIZE / SAMPLE_RATE, sample_rate=SAMPLE_RATE)
        self._spec_source.hide()
        self.mini_spectrum = SpectrumView(self._spec_source.latest_samples,
                                          fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=30)
        spec_card.add(self.mini_spectrum, 1)
        mini_row.addWidget(spec_card, stretch=1)

        root.addLayout(mini_row, stretch=2)

    # ── AppState wiring ──────────────────────────────────────────
    def _wire_app_state(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.pitch_changed.connect(self._on_pitch)
        self.app_state.connection_changed.connect(self._on_connection_changed)
        self.app_state.reference_pitch_changed.connect(
            lambda hz: self.reference_spin.setValue(hz))

    def _on_samples(self, chunk: np.ndarray):
        self.mini_waveform.append_samples(chunk)
        self._spec_source.append_samples(chunk)

    def _target_for(self, freq: float):
        """(index, cents) of the closest string, or (-1, None) in chromatic mode."""
        notes = INSTRUMENTS.get(self.instrument_combo.currentText(), [])
        if not notes:
            return -1, None
        a4 = self.app_state.reference_pitch_hz
        offsets = [cents_between(freq, note_name_to_freq(n, a4)) for n in notes]
        best = int(np.argmin(np.abs(offsets)))
        return best, offsets[best]

    def _on_pitch(self, freq: float, note: str, confidence: float, cents: float):
        if not self.isVisible():
            return
        shown_cents = None

        if note == "--" or freq <= 0:
            self.note_label.setText("--")
            self._set_note_color(Colors.text_disabled)
            self.freq_label.setText("Play a note")
            self.confidence_tile.set_value(0.0)
            self.intune_pill.set_state("Listening", "neutral")
            self.needle.set_inactive()
            self.string_chips.set_active(-1, False)
        else:
            string_idx, string_cents = self._target_for(freq)
            if string_idx >= 0:
                target = INSTRUMENTS[self.instrument_combo.currentText()][string_idx]
                shown_cents = string_cents
                self.note_label.setText(target)
                self.freq_label.setText(f"{freq:.1f} Hz  \u00b7  hearing {note}")
            else:
                shown_cents = cents
                self.note_label.setText(note)
                self.freq_label.setText(f"{freq:.1f} Hz")

            in_tune = abs(shown_cents) <= IN_TUNE_THRESHOLD_CENTS
            self.string_chips.set_active(string_idx, in_tune)
            self._set_note_color(Colors.status_good if in_tune else Colors.text_primary)
            self.confidence_tile.set_value(confidence * 100.0)
            self.needle.set_cents(shown_cents, active=True)

            if in_tune:
                self.intune_pill.set_state("In tune", "good")
            elif shown_cents > 0:
                self.intune_pill.set_state(f"+{shown_cents:.0f}\u00a2 sharp \u2014 tune down", "warn")
            else:
                self.intune_pill.set_state(f"{shown_cents:.0f}\u00a2 flat \u2014 tune up", "warn")

        now = time.time()
        if now - self._last_history_push >= HISTORY_SAMPLE_INTERVAL_S:
            self._last_history_push = now
            self.history_strip.push(shown_cents)

    def _set_note_color(self, color: str):
        # font set here too: the app-wide QSS font-size would override setFont()
        self.note_label.setStyleSheet(
            f"color: {color}; font-size: {Typography.size_display + 32}px; font-weight: 700;")

    def _on_instrument_changed(self, name: str):
        self.string_chips.set_notes(INSTRUMENTS.get(name, []))
        self.app_state.set_tuner_instrument(name)

    def _on_reference_changed(self, value: float):
        self.app_state.set_reference_pitch(value)

    def _on_connection_changed(self, connected: bool):
        if not connected:
            self.needle.set_inactive()

    # ── page lifecycle ───────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self.app_state.set_mode("TUNER")
