import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors
from app.ui.graphs.freq_axis import ColumnMap, draw_freq_labels

LUT_SIZE = 256
N_COLUMNS = 384          # internal image width; scaled to the widget
AXIS_H = 16


def _build_colormap_lut() -> np.ndarray:
    stops_hex = [Colors.viz_waterfall_lo, Colors.viz_waterfall_mid,
                 Colors.viz_waterfall_hi, Colors.viz_waterfall_peak]
    stops = np.array([[QtGui.QColor(h).red(), QtGui.QColor(h).green(), QtGui.QColor(h).blue()]
                      for h in stops_hex], dtype=np.float64)
    t = np.linspace(0, 1, LUT_SIZE)
    pos = t * (len(stops) - 1)
    idx = np.minimum(pos.astype(int), len(stops) - 2)
    frac = (pos - idx)[:, None]
    rgb = stops[idx] + (stops[idx + 1] - stops[idx]) * frac
    lut = np.zeros((LUT_SIZE, 4), dtype=np.uint8)
    lut[:, 0] = rgb[:, 2]   # B
    lut[:, 1] = rgb[:, 1]   # G
    lut[:, 2] = rgb[:, 0]   # R
    lut[:, 3] = 255
    return lut


class WaterfallView(QtWidgets.QWidget):
    """Scrolling spectrogram on the same log-frequency axis as SpectrumView.
    Fed one spectrum per frame via push_spectrum()."""

    def __init__(self, bin_freqs: np.ndarray, history_rows: int = 160,
                 db_floor: float = -80.0, db_ceil: float = -10.0, parent=None):
        super().__init__(parent)
        self.history_rows = history_rows
        self.db_floor = db_floor
        self.db_ceil = db_ceil
        self._col_map = ColumnMap(bin_freqs, N_COLUMNS)
        self._lut = _build_colormap_lut()

        # ring buffer of rows; drawn in two slices so nothing is copied per frame
        self._pixels = np.zeros((history_rows, N_COLUMNS, 4), dtype=np.uint8)
        self._pixels[:] = self._lut[0]
        self._head = 0

        self.setMinimumHeight(80)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

    def push_spectrum(self, bin_db: np.ndarray):
        cols = self._col_map.apply(bin_db)
        t = np.clip((cols - self.db_floor) / (self.db_ceil - self.db_floor), 0.0, 1.0)
        self._head = (self._head - 1) % self.history_rows
        self._pixels[self._head] = self._lut[(t * (LUT_SIZE - 1)).astype(np.int32)]
        self.update()

    def clear(self):
        self._pixels[:] = self._lut[0]
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        plot_h = h - AXIS_H
        p.fillRect(0, plot_h, w, AXIS_H, QtGui.QColor(Colors.bg_panel))

        img = QtGui.QImage(self._pixels.data, N_COLUMNS, self.history_rows,
                           self._pixels.strides[0], QtGui.QImage.Format_RGB32)
        p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
        # newest row is at _head; draw [head..end) then [0..head)
        first = self.history_rows - self._head
        row_h = plot_h / self.history_rows
        p.drawImage(QtCore.QRectF(0, 0, w, first * row_h), img,
                    QtCore.QRectF(0, self._head, N_COLUMNS, first))
        if self._head:
            p.drawImage(QtCore.QRectF(0, first * row_h, w, self._head * row_h), img,
                        QtCore.QRectF(0, 0, N_COLUMNS, self._head))

        draw_freq_labels(p, w, plot_h + 1, AXIS_H - 2)
