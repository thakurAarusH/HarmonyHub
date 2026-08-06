import math
import time

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.workers.song_identifier import SongIdentifier
from app.config import FFT_SIZE, SAMPLE_RATE, FINGERPRINT_WINDOW_S, FINGERPRINT_MIN_SCORE
from app.ui.theme import Colors, Spacing, Typography, Radius
from app.ui.icons import Icons
from app.ui.widgets.cards import Card
from app.ui.widgets.indicators import StatusPill
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView

STATE_IDLE = "idle"
STATE_LISTENING = "listening"
STATE_SEARCHING = "searching"
STATE_MATCH = "match"
STATE_NO_MATCH = "no_match"


CONFIDENCE_SCORE_CAP = 400.0


class ListeningIndicator(QtWidgets.QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(160, 160)
        self._state = STATE_IDLE
        self._progress = 0.0   # 0..1, used during LISTENING
        self._phase = 0.0
        self._flash_until = 0.0

        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, state: str):
        self._state = state
        if state in (STATE_MATCH, STATE_NO_MATCH):
            self._flash_until = time.perf_counter() + 1.2
        self.update()

    def set_progress(self, progress: float):
        self._progress = max(0.0, min(1.0, progress))
        self.update()

    def _tick(self):
        self._phase += 0.033
        if self._state in (STATE_MATCH, STATE_NO_MATCH) and time.perf_counter() > self._flash_until:
            self._state = STATE_IDLE
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))

        cx, cy = w / 2.0, h / 2.0
        base_r = min(w, h) * 0.32

        color, pulse_speed = {
            STATE_IDLE: (Colors.text_tertiary, 0.0),
            STATE_LISTENING: (Colors.accent, 2.2),
            STATE_SEARCHING: (Colors.status_warn, 4.0),
            STATE_MATCH: (Colors.status_good, 0.0),
            STATE_NO_MATCH: (Colors.status_error, 0.0),
        }[self._state]

        if pulse_speed > 0:
            pulse = (math.sin(self._phase * pulse_speed) + 1) / 2
        else:
            pulse = 0.5 if self._state in (STATE_MATCH, STATE_NO_MATCH) else 0.0

        # Outer halo
        halo = QtGui.QColor(color)
        halo.setAlphaF(0.10 + 0.18 * pulse)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QtCore.QPointF(cx, cy), base_r + 18 + 10 * pulse, base_r + 18 + 10 * pulse)

        # Progress ring during LISTENING
        if self._state == STATE_LISTENING:
            pen = QtGui.QPen(QtGui.QColor(Colors.border_default), 4)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            ring_r = base_r + 10
            p.drawEllipse(QtCore.QPointF(cx, cy), ring_r, ring_r)

            pen2 = QtGui.QPen(QtGui.QColor(color), 4)
            pen2.setCapStyle(Qt.RoundCap)
            p.setPen(pen2)
            rect = QtCore.QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
            span = int(360 * 16 * self._progress)
            p.drawArc(rect, 90 * 16, -span)

        # Core circle
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(color))
        p.drawEllipse(QtCore.QPointF(cx, cy), base_r, base_r)

        # Icon inside
        icon_name = {
            STATE_IDLE: "mic", STATE_LISTENING: "mic", STATE_SEARCHING: "search",
            STATE_MATCH: "check", STATE_NO_MATCH: "x",
        }[self._state]
        icon_rect = QtCore.QRectF(cx - base_r * 0.5, cy - base_r * 0.5, base_r, base_r)
        Icons.paint(p, icon_name, icon_rect, Colors.bg_panel, stroke_width=2.2)

        # State label
        label = {
            STATE_IDLE: "Ready", STATE_LISTENING: "Listening\u2026",
            STATE_SEARCHING: "Searching\u2026", STATE_MATCH: "Match Found",
            STATE_NO_MATCH: "No Match",
        }[self._state]
        p.setPen(QtGui.QColor(Colors.text_secondary))
        p.setFont(Typography.ui_font(Typography.size_body, QtGui.QFont.DemiBold))
        p.drawText(QtCore.QRectF(0, cy + base_r + 24, w, 24), Qt.AlignHCenter, label)


class SongIdentifierPage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.identifier = SongIdentifier()

        self._state = STATE_IDLE
        self._listen_buffer = []
        self._listen_samples_collected = 0

        self._build_ui()
        self._wire_signals()
        self._refresh_library_list()

    # ── UI construction ──────────────────────────────────────────
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        top_row = QtWidgets.QHBoxLayout()
        self.connection_pill = StatusPill("Disconnected", variant="error")
        top_row.addWidget(self.connection_pill)
        top_row.addStretch(1)
        root.addLayout(top_row)

        # Main listening card
        main_card = Card(hoverable=False)
        main_layout = main_card.content_layout()
        main_layout.setAlignment(Qt.AlignCenter)

        self.listening_indicator = ListeningIndicator()
        main_layout.addWidget(self.listening_indicator, alignment=Qt.AlignCenter)

        # Album artwork + song info (shown on match)
        self.artwork_label = QtWidgets.QLabel()
        self.artwork_label.setFixedSize(96, 96)
        self.artwork_label.setAlignment(Qt.AlignCenter)
        self.artwork_label.setStyleSheet(
            f"background: {Colors.bg_surface}; border-radius: {Radius.md}px;")
        self._set_generic_artwork()

        self.song_name_label = QtWidgets.QLabel("")
        self.song_name_label.setAlignment(Qt.AlignCenter)
        self.song_name_label.setFont(Typography.ui_font(Typography.size_h2, QtGui.QFont.Bold))
        self.song_name_label.setStyleSheet(f"color: {Colors.text_primary};")

        self.confidence_label = QtWidgets.QLabel("")
        self.confidence_label.setAlignment(Qt.AlignCenter)
        self.confidence_label.setProperty("variant", "secondary")

        result_col = QtWidgets.QVBoxLayout()
        result_col.addWidget(self.artwork_label, alignment=Qt.AlignCenter)
        result_col.addWidget(self.song_name_label)
        result_col.addWidget(self.confidence_label)
        main_layout.addLayout(result_col)

        self.listen_button = QtWidgets.QPushButton("\U0001f3a7  Listen")
        self.listen_button.setProperty("variant", "primary")
        self.listen_button.setFixedWidth(160)
        self.listen_button.clicked.connect(self._on_listen_clicked)
        main_layout.addWidget(self.listen_button, alignment=Qt.AlignCenter)

        root.addWidget(main_card, stretch=3)

        # Mini waveform + FFT
        mini_row = QtWidgets.QHBoxLayout()
        mini_row.setSpacing(Spacing.md)
        wave_card = Card(hoverable=False)
        wave_card.content_layout().addWidget(self._section_label("WAVEFORM"))
        self.mini_waveform = WaveformView(window_seconds=1.0, sample_rate=SAMPLE_RATE, fps=24)
        wave_card.content_layout().addWidget(self.mini_waveform)
        mini_row.addWidget(wave_card, stretch=1)

        spec_card = Card(hoverable=False)
        spec_card.content_layout().addWidget(self._section_label("FFT"))
        self.mini_spectrum = SpectrumView(fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=24)
        spec_card.content_layout().addWidget(self.mini_spectrum)
        mini_row.addWidget(spec_card, stretch=1)
        root.addLayout(mini_row, stretch=1)

        # Library management
        lib_card = Card(hoverable=False)
        lib_header = QtWidgets.QHBoxLayout()
        lib_header.addWidget(self._section_label("YOUR LIBRARY"))
        lib_header.addStretch(1)
        self.add_track_button = QtWidgets.QPushButton("+ Add Track")
        self.add_track_button.clicked.connect(self._on_add_track_clicked)
        lib_header.addWidget(self.add_track_button)
        lib_card.content_layout().addLayout(lib_header)

        self.library_list = QtWidgets.QListWidget()
        self.library_list.setMaximumHeight(140)
        lib_card.content_layout().addWidget(self.library_list)
        root.addWidget(lib_card, stretch=1)

    def _section_label(self, text):
        lbl = QtWidgets.QLabel(text)
        lbl.setProperty("variant", "h3")
        return lbl

    def _set_generic_artwork(self, image_path: str = None):
        pm = QtGui.QPixmap(96, 96)
        pm.fill(Qt.transparent)
        painter = QtGui.QPainter(pm)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        if image_path:
            loaded = QtGui.QPixmap(image_path)
            if not loaded.isNull():
                scaled = loaded.scaled(96, 96, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                painter.drawPixmap(0, 0, scaled)
                painter.end()
                self.artwork_label.setPixmap(pm)
                return
        Icons.paint(painter, "song_id", QtCore.QRectF(24, 24, 48, 48), Colors.text_tertiary, 1.5)
        painter.end()
        self.artwork_label.setPixmap(pm)

    # ── AppState + SongIdentifier wiring
    def _wire_signals(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.connection_changed.connect(self._sync_connection_pill)
        self._sync_connection_pill(self.app_state.is_connected)

        self.identifier.searching_started.connect(self._on_searching_started)
        self.identifier.match_found.connect(self._on_match_found)
        self.identifier.no_match.connect(self._on_no_match)
        self.identifier.library_changed.connect(self._refresh_library_list)

    def _on_samples(self, chunk: np.ndarray):
        self.mini_waveform.append_samples(chunk)
        recent = self.mini_waveform.latest_samples(FFT_SIZE)
        self.mini_spectrum.set_samples(recent)

        if self._state == STATE_LISTENING:
            self._listen_buffer.append(chunk.copy())
            self._listen_samples_collected += len(chunk)
            target_samples = FINGERPRINT_WINDOW_S * SAMPLE_RATE
            self.listening_indicator.set_progress(self._listen_samples_collected / target_samples)
            if self._listen_samples_collected >= target_samples:
                self._finish_listening()

    def _sync_connection_pill(self, connected: bool):
        self.connection_pill.set_state(
            "Connected" if connected else "Disconnected",
            "good" if connected else "error")

    # ── listen / identify flow
    def _on_listen_clicked(self):
        if self._state in (STATE_LISTENING, STATE_SEARCHING):
            return
        self._state = STATE_LISTENING
        self._listen_buffer = []
        self._listen_samples_collected = 0
        self.listening_indicator.set_state(STATE_LISTENING)
        self.listening_indicator.set_progress(0.0)
        self.listen_button.setEnabled(False)
        self.song_name_label.setText("")
        self.confidence_label.setText("")

    def _finish_listening(self):
        if not self._listen_buffer:
            self._state = STATE_IDLE
            self.listen_button.setEnabled(True)
            return
        samples = np.concatenate(self._listen_buffer)
        self._state = STATE_SEARCHING
        self.listening_indicator.set_state(STATE_SEARCHING)
        self.identifier.identify_async(samples, sample_rate=SAMPLE_RATE)

    def _on_searching_started(self):
        pass   # listening_indicator already shows SEARCHING from _finish_listening

    def _on_match_found(self, track_id: str, name: str, score: int):
        self._state = STATE_MATCH
        self.listening_indicator.set_state(STATE_MATCH)
        self.song_name_label.setText(name)
        confidence_pct = min(100.0, (score / CONFIDENCE_SCORE_CAP) * 100.0)
        self.confidence_label.setText(f"{confidence_pct:.0f}% confidence \u00b7 score {score}")
        image_path = self.identifier.tracks.get(track_id, {}).get("image_path")
        self._set_generic_artwork(image_path)
        self.listen_button.setEnabled(True)

    def _on_no_match(self):
        self._state = STATE_NO_MATCH
        self.listening_indicator.set_state(STATE_NO_MATCH)
        self.song_name_label.setText("No match found")
        lib_note = "" if self.identifier.track_count > 0 else " \u2014 your library is empty"
        self.confidence_label.setText(f"Not in your library{lib_note}")
        self._set_generic_artwork(None)
        self.listen_button.setEnabled(True)

    # ── library management ───────────────────────────────────────
    def _on_add_track_clicked(self):
        name, ok = QtWidgets.QInputDialog.getText(
            self, "Add Track", "Name for this reference clip:")
        if not ok or not name.strip():
            return
        self._pending_add_name = name.strip()
        self._add_buffer = []
        self._add_samples_collected = 0
        self.add_track_button.setEnabled(False)
        self.add_track_button.setText("Recording\u2026")

        self.app_state.samples_ready.connect(self._collect_for_add)

    def _collect_for_add(self, chunk: np.ndarray):
        self._add_buffer.append(chunk.copy())
        self._add_samples_collected += len(chunk)
        if self._add_samples_collected >= FINGERPRINT_WINDOW_S * SAMPLE_RATE:
            self.app_state.samples_ready.disconnect(self._collect_for_add)
            samples = np.concatenate(self._add_buffer)
            self.identifier.add_track(samples, self._pending_add_name, sample_rate=SAMPLE_RATE)
            self.add_track_button.setEnabled(True)
            self.add_track_button.setText("+ Add Track")

    def _refresh_library_list(self):
        self.library_list.clear()
        for track_id, info in self.identifier.tracks.items():
            item = QtWidgets.QListWidgetItem(f"{info['name']}  ({info['duration_s']:.1f}s)")
            item.setData(Qt.UserRole, track_id)
            self.library_list.addItem(item)

    # ── page lifecycle ───────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self.app_state.set_mode("SONGID")
