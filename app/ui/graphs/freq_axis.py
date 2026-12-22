"""Log-frequency axis shared by the spectrum and waterfall views, so both
line up column for column."""

import numpy as np
from PyQt5 import QtCore, QtGui

from app.config import DISPLAY_MIN_FREQ, DISPLAY_MAX_FREQ
from app.ui.theme import Colors, Typography

TICKS_HZ = (50, 100, 200, 500, 1000, 2000, 4000)


def freq_to_x(freq, width: float,
              f_min: float = DISPLAY_MIN_FREQ, f_max: float = DISPLAY_MAX_FREQ):
    t = (np.log10(np.maximum(freq, f_min)) - np.log10(f_min)) / (np.log10(f_max) - np.log10(f_min))
    return t * width


def x_to_freq(x, width: float,
              f_min: float = DISPLAY_MIN_FREQ, f_max: float = DISPLAY_MAX_FREQ):
    t = np.asarray(x, dtype=np.float64) / max(1.0, width)
    return 10 ** (np.log10(f_min) + t * (np.log10(f_max) - np.log10(f_min)))


class ColumnMap:
    """Precomputed mapping from FFT bins onto n_cols log-spaced columns.
    Low columns span less than one bin (interpolated); high columns span
    several (max-pooled, so narrow peaks never disappear)."""

    def __init__(self, bin_freqs: np.ndarray, n_cols: int):
        self.n_cols = n_cols
        self.bin_freqs = bin_freqs
        edges = x_to_freq(np.arange(n_cols + 1), n_cols)
        self.centers = np.sqrt(edges[:-1] * edges[1:])
        lo = np.searchsorted(bin_freqs, edges[:-1])
        hi = np.searchsorted(bin_freqs, edges[1:])
        self.limit = max(1, int(hi[-1]))
        self.lo = np.minimum(lo, self.limit - 1)
        self.pooled = hi > lo

    def apply(self, values: np.ndarray) -> np.ndarray:
        out = np.interp(self.centers, self.bin_freqs, values)
        pooled = np.maximum.reduceat(values[:self.limit], self.lo)
        out[self.pooled] = pooled[self.pooled]
        return out


def format_hz(f: float) -> str:
    return f"{f / 1000:g}k" if f >= 1000 else f"{f:g}"


def draw_freq_labels(p: QtGui.QPainter, width: int, y: float, height: float = 14,
                     grid_top: float = None, grid_bottom: float = None):
    font = Typography.mono_font(Typography.size_micro)
    p.setFont(font)
    for f in TICKS_HZ:
        x = float(freq_to_x(f, width))
        if grid_top is not None and grid_bottom is not None:
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1, QtCore.Qt.DotLine))
            p.drawLine(QtCore.QPointF(x, grid_top), QtCore.QPointF(x, grid_bottom))
        p.setPen(QtGui.QColor(Colors.text_tertiary))
        p.drawText(QtCore.QRectF(x + 3, y, 40, height),
                   QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, format_hz(f))
