import collections
import time

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors
from app.ui.graphs.fastpath import polygon


_FULL_SCALE_RMS = 32767.0 / np.sqrt(2.0)


class WaveformView(QtWidgets.QWidget):
    def __init__(self, window_seconds: float = 2.0, sample_rate: int = 8000,
                 fps: int = 30, autoscale: bool = False, parent=None):
        super().__init__(parent)
        self.autoscale = autoscale
        self._display_peak = 1000.0
        self.sample_rate = sample_rate
        self.capacity = max(2, int(window_seconds * sample_rate))


        self._buffer = np.zeros(self.capacity, dtype=np.float32)
        self._scratch = np.zeros(self.capacity, dtype=np.float32)
        self._write_pos = 0
        self._filled = 0

        self._current_level_db = -60.0
        self._paint_timestamps = collections.deque(maxlen=30)

        self.setMinimumHeight(70)

        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._dirty = False
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / fps))

    def _on_tick(self):
        # repaint only when new audio arrived and someone can see it
        if self._dirty and self.isVisible():
            self._dirty = False
            self.update()

    #data ingestion-cheap, called whenever audio arrives
    def append_samples(self, chunk: np.ndarray):
        n = len(chunk)
        if n == 0:
            return
        chunk = chunk.astype(np.float32, copy=False)

        rms = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64))))
        level = float(20.0 * np.log10(rms / _FULL_SCALE_RMS + 1e-12))
        # fast attack, slow release so the readout is legible
        if level > self._current_level_db:
            self._current_level_db = level
        else:
            self._current_level_db += (level - self._current_level_db) * 0.08

        self._dirty = True
        if n >= self.capacity:
            self._buffer[:] = chunk[-self.capacity:]
            self._write_pos = 0
            self._filled = self.capacity
            return

        end = self._write_pos + n
        if end <= self.capacity:
            self._buffer[self._write_pos:end] = chunk
        else:
            first_part = self.capacity - self._write_pos
            self._buffer[self._write_pos:] = chunk[:first_part]
            self._buffer[:n - first_part] = chunk[first_part:]
        self._write_pos = end % self.capacity
        self._filled = min(self.capacity, self._filled + n)

    def latest_samples(self, n: int) -> np.ndarray:
        ordered = self._ordered_view()
        if len(ordered) <= n:
            return ordered
        return ordered[-n:]

    @property
    def current_level_db(self) -> float:

        return self._current_level_db

    @property
    def measured_fps(self) -> float:

        if len(self._paint_timestamps) < 2:
            return 0.0
        span = self._paint_timestamps[-1] - self._paint_timestamps[0]
        if span <= 0:
            return 0.0
        return (len(self._paint_timestamps) - 1) / span

    def clear(self):
        self._buffer.fill(0.0)
        self._write_pos = 0
        self._filled = 0
        self._current_level_db = -60.0
        self.update()

    def _ordered_view(self) -> np.ndarray:

        if self._filled < self.capacity:
            return self._buffer[:self._filled]
        n_tail = self.capacity - self._write_pos
        self._scratch[:n_tail] = self._buffer[self._write_pos:]
        self._scratch[n_tail:] = self._buffer[:self._write_pos]
        return self._scratch

    #rendering
    def paintEvent(self, event):
        self._paint_timestamps.append(time.perf_counter())

        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))

        cy = h / 2.0
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(0, int(cy), w, int(cy))

        data = self._ordered_view()
        n_cols = max(1, w)
        if len(data) < 2 or w <= 0:
            return

        col_min, col_max = self._envelope(data, n_cols)

        full_scale = 32768.0
        if self.autoscale:
            # follow the signal's peak (fast up, slow down) so quiet notes stay readable
            peak = max(500.0, float(np.max(np.abs(data))))
            rate = 0.5 if peak > self._display_peak else 0.05
            self._display_peak += (peak - self._display_peak) * rate
            full_scale = self._display_peak
        scale = (h * 0.42) / full_scale
        y_top = cy - col_max * scale
        y_bot = cy - col_min * scale

        # min/max envelope as one closed shape: top edge left->right, bottom edge back
        y_bot = np.maximum(y_bot, y_top + 1.0)
        xs = np.arange(n_cols, dtype=np.float64)
        shape = polygon(np.concatenate([xs, xs[::-1]]), np.concatenate([y_top, y_bot[::-1]]))
        color = QtGui.QColor(Colors.viz_waveform)
        # vertical strokes gain nothing from antialiasing and it's the costly part
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)
        p.setPen(QtGui.QPen(color, 1.0))
        p.setBrush(color)
        p.drawPolygon(shape)

    @staticmethod
    def _envelope(data: np.ndarray, n_cols: int):

        if len(data) >= n_cols:
            usable_len = (len(data) // n_cols) * n_cols
            if usable_len >= n_cols:
                trimmed = data[-usable_len:]
                chunks = trimmed.reshape(n_cols, -1)
                return chunks.min(axis=1), chunks.max(axis=1)
        xs = np.linspace(0, len(data) - 1, n_cols)
        vals = np.interp(xs, np.arange(len(data)), data)
        return vals, vals

    def resizeEvent(self, event):
        super().resizeEvent(event)

