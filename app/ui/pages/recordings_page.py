import os

import numpy as np
import soundfile as sf
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import RECORDINGS_DIR, SAMPLE_RATE
from app.core.audio_io import list_recordings, load_audio
from app.ui.theme import Colors, Spacing
from app.ui.widgets.cards import SectionCard

try:
    from PyQt5 import QtMultimedia
except ImportError:      # playback falls back to the system player
    QtMultimedia = None


def _format_duration(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _format_size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


class RecordingPreview(QtWidgets.QWidget):
    """Static waveform of the selected file with a playhead. Click to seek."""

    seek_requested = QtCore.pyqtSignal(float)    # 0..1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._env_min = None
        self._env_max = None
        self._position = 0.0
        self.setMinimumHeight(110)
        self.setCursor(Qt.PointingHandCursor)

    def load(self, path: str):
        self._env_min = self._env_max = None
        self._position = 0.0
        if path:
            try:
                data, _sr = sf.read(path, dtype="int16", always_2d=True)
                mono = data.mean(axis=1)
                cols = 600
                usable = (len(mono) // cols) * cols
                if usable >= cols:
                    chunks = mono[:usable].reshape(cols, -1)
                    self._env_min, self._env_max = chunks.min(axis=1), chunks.max(axis=1)
            except RuntimeError:
                pass
        self.update()

    def set_position(self, fraction: float):
        self._position = max(0.0, min(1.0, fraction))
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.width() > 0:
            self.seek_requested.emit(event.x() / self.width())

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))
        cy = h / 2
        if self._env_min is None:
            p.setPen(QtGui.QColor(Colors.text_tertiary))
            p.drawText(self.rect(), Qt.AlignCenter, "Select a recording")
            return
        peak = max(1.0, float(np.max(np.abs(self._env_max))), float(np.max(np.abs(self._env_min))))
        scale = (h * 0.45) / peak
        xs = np.linspace(0, len(self._env_min) - 1, max(1, w)).astype(int)
        play_x = self._position * w
        played = QtGui.QPen(QtGui.QColor(Colors.viz_waveform), 1)
        rest = QtGui.QPen(QtGui.QColor(Colors.text_tertiary), 1)
        for x in range(w):
            i = xs[x]
            p.setPen(played if x <= play_x else rest)
            p.drawLine(QtCore.QPointF(x, cy - self._env_max[i] * scale),
                       QtCore.QPointF(x, cy - self._env_min[i] * scale))
        if self._position > 0:
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.text_primary), 1.5))
            p.drawLine(QtCore.QPointF(play_x, 0), QtCore.QPointF(play_x, h))


class RecordingsPage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._items = []
        self._player = None
        if QtMultimedia is not None:
            self._player = QtMultimedia.QMediaPlayer(self)
            self._player.setNotifyInterval(40)
            self._player.positionChanged.connect(self._on_player_position)
            self._player.stateChanged.connect(self._on_player_state)
            self._player.error.connect(self._on_player_error)

        self._build_ui()
        app_state.recording_saved.connect(lambda _p: self.refresh())
        self.refresh()

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        open_btn = QtWidgets.QPushButton("Open folder")
        open_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(RECORDINGS_DIR)))
        refresh_btn = QtWidgets.QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)

        list_card = SectionCard("Recordings", actions=(refresh_btn, open_btn))
        self.summary = QtWidgets.QLabel("")
        self.summary.setProperty("variant", "tertiary")
        list_card.add(self.summary)

        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Name", "Length", "Recorded", "Size"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for col in (1, 2, 3):
            header.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.doubleClicked.connect(lambda _i: self._toggle_play())
        list_card.add(self.table, 1)
        root.addWidget(list_card, stretch=3)

        self.play_button = QtWidgets.QPushButton("▶  Play")
        self.play_button.setProperty("variant", "primary")
        self.play_button.setMinimumWidth(110)
        self.play_button.clicked.connect(self._toggle_play)
        self.to_library_button = QtWidgets.QPushButton("Add to song library")
        self.to_library_button.clicked.connect(self._add_to_library)
        self.rename_button = QtWidgets.QPushButton("Rename")
        self.rename_button.clicked.connect(self._rename)
        self.delete_button = QtWidgets.QPushButton("Delete")
        self.delete_button.setProperty("variant", "danger")
        self.delete_button.clicked.connect(self._delete)

        preview_card = SectionCard("Preview", actions=(
            self.play_button, self.to_library_button, self.rename_button, self.delete_button))
        self.preview = RecordingPreview()
        self.preview.seek_requested.connect(self._seek)
        preview_card.add(self.preview, 1)
        self.time_label = QtWidgets.QLabel("")
        self.time_label.setProperty("variant", "secondary")
        preview_card.add(self.time_label)
        root.addWidget(preview_card, stretch=2)

        self._sync_buttons()

    # ── data
    def refresh(self):
        selected = self._selected()
        selected_path = selected["path"] if selected else None
        self._items = list_recordings()
        self.table.setRowCount(len(self._items))
        total = 0.0
        for row, rec in enumerate(self._items):
            total += rec["duration_s"]
            cells = [rec["name"], _format_duration(rec["duration_s"]),
                     rec["modified"].strftime("%d %b %Y  %H:%M"), _format_size(rec["size"])]
            for col, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                if col:
                    item.setForeground(QtGui.QColor(Colors.text_secondary))
                self.table.setItem(row, col, item)
            if rec["path"] == selected_path:
                self.table.selectRow(row)
        n = len(self._items)
        self.summary.setText(
            f"{n} recording{'s' if n != 1 else ''} · {_format_duration(total)} total · {RECORDINGS_DIR}"
            if n else "No recordings yet. Hit Record on the Live page.")
        if not self._selected():
            self.preview.load(None)
        self._sync_buttons()

    def _selected(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        row = rows[0].row()
        return self._items[row] if 0 <= row < len(self._items) else None

    def _sync_buttons(self):
        has = self._selected() is not None
        for b in (self.play_button, self.to_library_button, self.rename_button, self.delete_button):
            b.setEnabled(has)

    def _on_selection_changed(self):
        self._stop()
        rec = self._selected()
        self.preview.load(rec["path"] if rec else None)
        self.time_label.setText(f"0:00 / {_format_duration(rec['duration_s'])}" if rec else "")
        self._sync_buttons()

    # ── playback
    def _toggle_play(self):
        rec = self._selected()
        if rec is None:
            return
        if self._player is None:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(rec["path"]))
            return
        if self._player.state() == QtMultimedia.QMediaPlayer.PlayingState:
            self._player.pause()
            return
        url = QtCore.QUrl.fromLocalFile(rec["path"])
        if self._player.media().canonicalUrl() != url:
            self._player.setMedia(QtMultimedia.QMediaContent(url))
        self._player.play()

    def _stop(self):
        if self._player is not None:
            self._player.stop()
        self.preview.set_position(0.0)

    def _seek(self, fraction: float):
        rec = self._selected()
        if rec is None or self._player is None:
            return
        if self._player.media().isNull():
            self._toggle_play()
        self._player.setPosition(int(fraction * rec["duration_s"] * 1000))

    def _on_player_position(self, ms: int):
        rec = self._selected()
        if rec and rec["duration_s"] > 0:
            self.preview.set_position(ms / 1000.0 / rec["duration_s"])
            self.time_label.setText(f"{_format_duration(ms / 1000)} / {_format_duration(rec['duration_s'])}")

    def _on_player_state(self, state):
        playing = state == QtMultimedia.QMediaPlayer.PlayingState
        self.play_button.setText("⏸  Pause" if playing else "▶  Play")

    def _on_player_error(self, *_):
        rec = self._selected()
        self._player.stop()
        if rec:   # no usable audio backend; hand it to the system player instead
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(rec["path"]))

    # ── actions
    def _add_to_library(self):
        rec = self._selected()
        if rec is None:
            return
        default = os.path.splitext(rec["name"])[0]
        name, ok = QtWidgets.QInputDialog.getText(self, "Add to song library", "Song name:", text=default)
        if not ok or not name.strip():
            return
        samples = load_audio(rec["path"], SAMPLE_RATE)
        self.app_state.song_identifier.add_track(samples, name.strip(), source="recording")
        QtWidgets.QMessageBox.information(self, "Added", f"“{name.strip()}” is now in the Song ID library.")

    def _rename(self):
        rec = self._selected()
        if rec is None:
            return
        base = os.path.splitext(rec["name"])[0]
        name, ok = QtWidgets.QInputDialog.getText(self, "Rename recording", "File name:", text=base)
        name = name.strip().replace("/", "_") if ok else ""
        if not name or name == base:
            return
        target = os.path.join(RECORDINGS_DIR, name + ".wav")
        if os.path.exists(target):
            QtWidgets.QMessageBox.warning(self, "Rename", "A recording with that name already exists.")
            return
        self._stop()
        if self._player is not None:
            self._player.setMedia(QtMultimedia.QMediaContent())
        os.rename(rec["path"], target)
        self.refresh()

    def _delete(self):
        rec = self._selected()
        if rec is None:
            return
        if QtWidgets.QMessageBox.question(
                self, "Delete recording", f"Delete {rec['name']}? This can't be undone."
        ) != QtWidgets.QMessageBox.Yes:
            return
        self._stop()
        if self._player is not None:
            self._player.setMedia(QtMultimedia.QMediaContent())
        os.remove(rec["path"])
        self.refresh()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._player is not None:
            self._player.pause()
