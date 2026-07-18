"""
app/ui/widgets/waveform_view.py
==================================
Continuously-scrolling oscilloscope-style waveform. Renders a min/max
envelope per pixel column rather than every sample point — this is how
real oscilloscope and DAW displays work, and it means render cost is
bounded by widget WIDTH IN PIXELS, not by how many seconds of audio are
buffered. A ring buffer means "continuously scrolling" comes for free:
we always render whatever the buffer currently holds, and new samples
naturally push old ones out.
"""

import collections
import time

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors

# Full-scale int16 sine RMS = amplitude / sqrt(2) -- verified empirically
# against amplitude/sqrt(2) exactly. This is the 0 dBFS reference for
# current_level_db, independent from SpectrumView's own dBFS reference
# (which calibrates FFT bin magnitude, a different quantity).
_FULL_SCALE_RMS = 32767.0 / np.sqrt(2.0)


class WaveformView(QtWidgets.QWidget):
    def __init__(self, window_seconds: float = 2.0, sample_rate: int = 8000,
                 fps: int = 30, parent=None):
        super().__init__(parent)
        self.sample_rate = sample_rate
        self.capacity = max(2, int(window_seconds * sample_rate))

        # The buffer + its scratch un-wrap target are allocated once and
        # reused for the widget's entire lifetime — no per-frame allocation.
        self._buffer = np.zeros(self.capacity, dtype=np.float32)
        self._scratch = np.zeros(self.capacity, dtype=np.float32)
        self._write_pos = 0
        self._filled = 0

        self._current_level_db = -60.0
        self._paint_timestamps = collections.deque(maxlen=30)

        self.setMinimumHeight(70)
        # We paint every pixel ourselves every frame -- tell Qt not to
        # waste time clearing the background first.
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(int(1000 / fps))

    # ── data ingestion — cheap, called whenever audio arrives ────
    def append_samples(self, chunk: np.ndarray):
        n = len(chunk)
        if n == 0:
            return
        chunk = chunk.astype(np.float32, copy=False)

        rms = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64))))
        self._current_level_db = float(20.0 * np.log10(rms / _FULL_SCALE_RMS + 1e-12))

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
        """Last n samples in chronological order, for other widgets
        (SpectrumView, WaterfallView) that need the same buffered audio
        without maintaining a second, duplicate ring buffer. Returns
        fewer than n if the buffer doesn't hold that much yet."""
        ordered = self._ordered_view()
        if len(ordered) <= n:
            return ordered
        return ordered[-n:]

    @property
    def current_level_db(self) -> float:
        """RMS signal level in dBFS, of the most recently appended chunk.
        0 dBFS reference is a full-scale int16 sine's RMS
        (amplitude/sqrt(2)), verified empirically against the analytic
        formula in this module's tests."""
        return self._current_level_db

    @property
    def measured_fps(self) -> float:
        """Actual achieved paint rate over the last ~30 frames -- a real
        oscilloscope shows its own refresh rate; so does this."""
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

    def _ordered_view(self) -> np.ndarray:
        """Buffer contents in chronological order (oldest first),
        reusing the scratch array when un-wrapping is needed — no
        allocation on the hot path."""
        if self._filled < self.capacity:
            return self._buffer[:self._filled]
        n_tail = self.capacity - self._write_pos
        self._scratch[:n_tail] = self._buffer[self._write_pos:]
        self._scratch[n_tail:] = self._buffer[:self._write_pos]
        return self._scratch

    # ── rendering ────────────────────────────────────────────────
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

        scale = (h * 0.42) / 32768.0
        y_top = cy - col_max * scale
        y_bot = cy - col_min * scale

        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_waveform), 1.4))
        lines = [QtCore.QLineF(x, y_top[x], x, y_bot[x]) for x in range(n_cols)]
        p.drawLines(lines)

    @staticmethod
    def _envelope(data: np.ndarray, n_cols: int):
        """Vectorized per-pixel-column min/max. Falls back to simple
        interpolation when there isn't yet enough data to fill every
        column (early after startup, before the ring buffer is full)."""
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
        # Nothing buffer-side to resize -- envelope columns are recomputed
        # from self.width() every paint, so a new width just changes
        # n_cols on the next frame with no special-casing needed.
