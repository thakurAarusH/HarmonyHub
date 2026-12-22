import math
import time

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.core.audio_io import AUDIO_FILE_FILTER
from app.config import (
    FFT_SIZE, SAMPLE_RATE, FINGERPRINT_WINDOW_S, FINGERPRINT_ADD_WINDOW_S,
)
from app.ui.theme import Colors, Spacing, Typography, Radius
from app.ui.icons import Icons
from app.ui.widgets.cards import Card, SectionCard
from app.ui.widgets.connection_pill import ConnectionPill
from app.ui.graphs.waveform_view import WaveformView
from app.ui.graphs.spectrum_view import SpectrumView

STATE_IDLE = "idle"
STATE_LISTENING = "listening"
STATE_SEARCHING = "searching"
STATE_MATCH = "match"
STATE_NO_MATCH = "no_match"


# landmarks aligned -> confidence: 12 (the match threshold) ~55%, 25 ~81%, 50 ~96%
CONFIDENCE_SCALE = 15.0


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
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_surface))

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
        Icons.paint(p, icon_name, icon_rect, Colors.bg_surface, stroke_width=2.2)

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
        self.identifier = app_state.song_identifier

        self._state = STATE_IDLE
        self._listen_buffer = []
        self._listen_samples_collected = 0
        self._add_name = None
        self._add_buffer = []
        self._add_samples_collected = 0

        self._build_ui()
        self._wire_signals()
        self._refresh_library_list()

    # ── UI construction ──────────────────────────────────────────
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        top_row = QtWidgets.QHBoxLayout()
        top_row.addWidget(ConnectionPill(self.app_state))
        top_row.addStretch(1)
        hint = QtWidgets.QLabel("Matches against your own library, fully offline")
        hint.setProperty("variant", "tertiary")
        top_row.addWidget(hint)
        root.addLayout(top_row)

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(Spacing.md)
        root.addLayout(body, stretch=1)

        # left column: listen + live view
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(Spacing.md)
        body.addLayout(left, stretch=3)

        main_card = Card(hoverable=False)
        main_layout = main_card.content_layout()
        main_layout.setAlignment(Qt.AlignCenter)

        self.listening_indicator = ListeningIndicator()
        main_layout.addWidget(self.listening_indicator, 1)

        self.artwork_label = QtWidgets.QLabel()
        self.artwork_label.setFixedSize(72, 72)
        self.artwork_label.setAlignment(Qt.AlignCenter)
        self.artwork_label.setStyleSheet(
            f"background: {Colors.bg_base}; border-radius: {Radius.md}px;")
        self.artwork_label.hide()

        self.song_name_label = QtWidgets.QLabel("")
        self.song_name_label.setAlignment(Qt.AlignCenter)
        self.song_name_label.setStyleSheet(
            f"color: {Colors.text_primary}; font-size: {Typography.size_h1 + 4}px; font-weight: 700;")

        self.confidence_label = QtWidgets.QLabel(
            f"Press Listen and play a song from your library for {FINGERPRINT_WINDOW_S:.0f} seconds")
        self.confidence_label.setAlignment(Qt.AlignCenter)
        self.confidence_label.setProperty("variant", "secondary")

        main_layout.addWidget(self.artwork_label, alignment=Qt.AlignCenter)
        main_layout.addWidget(self.song_name_label)
        main_layout.addWidget(self.confidence_label)
        main_layout.addSpacing(Spacing.sm)

        self.listen_button = QtWidgets.QPushButton("Listen")
        self.listen_button.setProperty("variant", "primary")
        self.listen_button.setFixedWidth(180)
        self.listen_button.setMinimumHeight(38)
        self.listen_button.clicked.connect(self._on_listen_clicked)
        main_layout.addWidget(self.listen_button, alignment=Qt.AlignCenter)
        left.addWidget(main_card, stretch=3)

        spec_card = SectionCard("Spectrum")
        self.mini_waveform = WaveformView(window_seconds=FFT_SIZE / SAMPLE_RATE, sample_rate=SAMPLE_RATE)
        self.mini_waveform.hide()
        self.mini_spectrum = SpectrumView(self.mini_waveform.latest_samples,
                                          fft_size=FFT_SIZE, sample_rate=SAMPLE_RATE, fps=30)
        spec_card.add(self.mini_spectrum, 1)
        left.addWidget(spec_card, stretch=1)

        # right column: library
        self.import_button = QtWidgets.QPushButton("Import file")
        self.import_button.setToolTip("Add songs from WAV / FLAC / MP3 / OGG files")
        self.import_button.clicked.connect(self._on_import_clicked)
        self.add_track_button = QtWidgets.QPushButton("Record")
        self.add_track_button.setToolTip(
            f"Capture {FINGERPRINT_ADD_WINDOW_S:.0f} s from the microphone as a new library entry")
        self.add_track_button.clicked.connect(self._on_add_track_clicked)

        lib_card = SectionCard("Library", actions=(self.import_button, self.add_track_button))
        self.library_count = QtWidgets.QLabel("")
        self.library_count.setProperty("variant", "tertiary")
        lib_card.add(self.library_count)

        self.library_list = QtWidgets.QListWidget()
        self.library_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.library_list.customContextMenuRequested.connect(self._on_library_menu)
        self.library_list.itemDoubleClicked.connect(lambda _i: self._rename_selected())
        lib_card.add(self.library_list, 1)

        lib_buttons = QtWidgets.QHBoxLayout()
        rename_btn = QtWidgets.QPushButton("Rename")
        rename_btn.setProperty("variant", "ghost")
        rename_btn.clicked.connect(self._rename_selected)
        delete_btn = QtWidgets.QPushButton("Delete")
        delete_btn.setProperty("variant", "ghost")
        delete_btn.clicked.connect(self._delete_selected)
        lib_buttons.addStretch(1)
        lib_buttons.addWidget(rename_btn)
        lib_buttons.addWidget(delete_btn)
        lib_card.content_layout().addLayout(lib_buttons)
        body.addWidget(lib_card, stretch=2)

        # Space = Listen, only while this page is showing
        self._space = QtWidgets.QShortcut(QtGui.QKeySequence(Qt.Key_Space), self)
        self._space.setContext(Qt.WindowShortcut)
        self._space.setEnabled(False)
        self._space.activated.connect(self._on_listen_clicked)

    def _set_artwork(self, image_path: str = None):
        if not image_path:
            self.artwork_label.hide()
            return
        loaded = QtGui.QPixmap(image_path)
        if loaded.isNull():
            self.artwork_label.hide()
            return
        self.artwork_label.setPixmap(
            loaded.scaled(72, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        self.artwork_label.show()

    # ── AppState + SongIdentifier wiring
    def _wire_signals(self):
        self.app_state.samples_ready.connect(self._on_samples)
        self.app_state.engine_lost.connect(self._cancel_capture)

        self.identifier.match_found.connect(self._on_match_found)
        self.identifier.no_match.connect(self._on_no_match)
        self.identifier.library_changed.connect(self._refresh_library_list)
        self.identifier.import_failed.connect(self._on_import_failed)
        self.identifier.track_added.connect(self._on_track_added)

    def _on_samples(self, chunk: np.ndarray):
        self.mini_waveform.append_samples(chunk)

        if self._state == STATE_LISTENING:
            self._listen_buffer.append(chunk.copy())
            self._listen_samples_collected += len(chunk)
            target_samples = FINGERPRINT_WINDOW_S * SAMPLE_RATE
            self.listening_indicator.set_progress(self._listen_samples_collected / target_samples)
            if self._listen_samples_collected >= target_samples:
                self._finish_listening()

        if self._add_name is not None:
            self._add_buffer.append(chunk.copy())
            self._add_samples_collected += len(chunk)
            target = FINGERPRINT_ADD_WINDOW_S * SAMPLE_RATE
            left_s = max(0, (target - self._add_samples_collected) / SAMPLE_RATE)
            self.add_track_button.setText(f"Recording\u2026 {left_s:.0f}s")
            if self._add_samples_collected >= target:
                samples = np.concatenate(self._add_buffer)
                name = self._add_name
                self._reset_add_capture()
                self.identifier.add_track(samples, name, sample_rate=SAMPLE_RATE)

    def _cancel_capture(self):
        if self._state == STATE_LISTENING:
            self._state = STATE_IDLE
            self.listening_indicator.set_state(STATE_IDLE)
            self.listen_button.setEnabled(True)
            self.listen_button.setText("Listen")
        self._reset_add_capture()

    def _reset_add_capture(self):
        self._add_name = None
        self._add_buffer = []
        self._add_samples_collected = 0
        self.add_track_button.setEnabled(True)
        self.add_track_button.setText("Record")

    # ── listen / identify flow
    def _on_listen_clicked(self):
        if self._state == STATE_LISTENING:
            self._finish_listening()          # stop early with what we have
            return
        if self._state == STATE_SEARCHING:
            return
        if not self.app_state.is_connected:
            self.confidence_label.setText("No audio source. Connect the ESP32 or start demo mode in Settings.")
            return
        if self.identifier.track_count == 0:
            self.song_name_label.setText("Your library is empty")
            self.confidence_label.setText("Import a song file or record one first, then try again.")
            return
        self._state = STATE_LISTENING
        self._listen_buffer = []
        self._listen_samples_collected = 0
        self.listening_indicator.set_state(STATE_LISTENING)
        self.listening_indicator.set_progress(0.0)
        self.listen_button.setText("Identify now")
        self.song_name_label.setText("")
        self.confidence_label.setText("Listening\u2026")
        self._set_artwork(None)
        self.app_state.send_song_status("SEARCHING")

    def _finish_listening(self):
        if self._listen_samples_collected < SAMPLE_RATE * 2:
            return     # under 2 s is not enough to match anything
        samples = np.concatenate(self._listen_buffer)
        self._listen_buffer = []
        self._state = STATE_SEARCHING
        self.listening_indicator.set_state(STATE_SEARCHING)
        self.listen_button.setEnabled(False)
        self.listen_button.setText("Searching\u2026")
        self.confidence_label.setText("Comparing fingerprints\u2026")
        self.identifier.identify_async(samples, sample_rate=SAMPLE_RATE)

    def _on_match_found(self, track_id: str, name: str, score: int):
        self._state = STATE_IDLE
        self.listening_indicator.set_state(STATE_MATCH)
        self.song_name_label.setText(name)
        confidence_pct = (1.0 - math.exp(-score / CONFIDENCE_SCALE)) * 100.0
        self.confidence_label.setText(f"{confidence_pct:.0f}% confidence \u00b7 {score} aligned landmarks")
        self._set_artwork(self.identifier.tracks.get(track_id, {}).get("image_path"))
        self.listen_button.setEnabled(True)
        self.listen_button.setText("Listen again")
        self.app_state.send_song_status("MATCH", name)
        for i in range(self.library_list.count()):
            item = self.library_list.item(i)
            if item.data(Qt.UserRole) == track_id:
                self.library_list.setCurrentItem(item)

    def _on_no_match(self, best_score: int):
        self._state = STATE_IDLE
        self.listening_indicator.set_state(STATE_NO_MATCH)
        self.song_name_label.setText("No match")
        self.confidence_label.setText(
            "Not in your library. Play it louder or closer to the mic, or add it first.")
        self._set_artwork(None)
        self.listen_button.setEnabled(True)
        self.listen_button.setText("Listen again")
        self.app_state.send_song_status("NOMATCH")

    # ── library management ───────────────────────────────────────
    def _on_import_clicked(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Import songs", QtCore.QDir.homePath(), AUDIO_FILE_FILTER)
        for path in paths:
            self.identifier.import_file_async(path)
        if paths:
            self.library_count.setText(f"Importing {len(paths)} file(s)\u2026")

    def _on_import_failed(self, name: str, error: str):
        QtWidgets.QMessageBox.warning(self, "Import failed", f"Could not import \u201c{name}\u201d:\n{error}")
        self._refresh_library_list()

    def _on_track_added(self, track_id: str, name: str):
        self._refresh_library_list()

    def _on_add_track_clicked(self):
        if self._add_name is not None:
            self._reset_add_capture()       # second click cancels
            return
        if not self.app_state.is_connected:
            QtWidgets.QMessageBox.information(
                self, "No audio source", "Connect the ESP32 (or start demo mode) to record a track.")
            return
        name, ok = QtWidgets.QInputDialog.getText(
            self, "Record a track",
            f"Song name. Start playing it, then press OK.\n"
            f"{FINGERPRINT_ADD_WINDOW_S:.0f} seconds will be captured.")
        if not ok or not name.strip():
            return
        self._add_name = name.strip()
        self._add_buffer = []
        self._add_samples_collected = 0

    def _selected_track(self):
        item = self.library_list.currentItem()
        return item.data(Qt.UserRole) if item is not None else None

    def _rename_selected(self):
        track_id = self._selected_track()
        if not track_id:
            return
        old = self.identifier.tracks[track_id]["name"]
        name, ok = QtWidgets.QInputDialog.getText(self, "Rename", "Song name:", text=old)
        if ok and name.strip():
            self.identifier.rename_track(track_id, name.strip())

    def _delete_selected(self):
        track_id = self._selected_track()
        if not track_id:
            return
        name = self.identifier.tracks[track_id]["name"]
        if QtWidgets.QMessageBox.question(
                self, "Delete", f"Remove \u201c{name}\u201d from the library?") == QtWidgets.QMessageBox.Yes:
            self.identifier.remove_track(track_id)

    def _on_library_menu(self, pos):
        if self.library_list.itemAt(pos) is None:
            return
        menu = QtWidgets.QMenu(self)
        menu.addAction("Rename", self._rename_selected)
        menu.addAction("Delete", self._delete_selected)
        menu.exec_(self.library_list.mapToGlobal(pos))

    def _refresh_library_list(self):
        self.library_list.clear()
        tracks = sorted(self.identifier.tracks.items(), key=lambda kv: kv[1]["name"].lower())
        for track_id, info in tracks:
            source = "file" if info.get("source") == "file" else "mic"
            item = QtWidgets.QListWidgetItem(f"{info['name']}\n{info['duration_s']:.0f} s \u00b7 {source}")
            item.setData(Qt.UserRole, track_id)
            self.library_list.addItem(item)
        n = len(tracks)
        text = f"{n} track{'s' if n != 1 else ''}"
        if self.identifier.skipped_old_format:
            text += f" \u00b7 {self.identifier.skipped_old_format} old-format entries ignored (re-add them)"
        self.library_count.setText(text)

    # ── page lifecycle ───────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self._space.setEnabled(True)
        self.app_state.set_mode("SONGID")

    def hideEvent(self, event):
        super().hideEvent(event)
        self._space.setEnabled(False)
