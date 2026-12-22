import time
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors, Typography
from app.ui.graphs.freq_axis import ColumnMap, draw_freq_labels, freq_to_x, format_hz
from app.ui.graphs.fastpath import polygon
from app.config import DISPLAY_MIN_FREQ

DB_FLOOR = -80.0
DB_CEIL = 0.0
GRID_DB_LINES = (-20, -40, -60)
AXIS_H = 16


class SpectrumView(QtWidgets.QWidget):
    """Log-frequency spectrum analyser.

    Pulls the latest samples from `source` (a callable returning up to n
    samples) once per frame instead of being pushed an FFT per audio chunk,
    and does nothing at all while hidden."""

    def __init__(self, source, fft_size: int = 2048, sample_rate: int = 8000, fps: int = 30,
                 smoothing_tau: float = 0.06, peak_hold_decay_db_per_sec: float = 30.0,
                 show_axis: bool = True, parent=None):
        super().__init__(parent)
        self.source = source
        self.fft_size = fft_size
        self.sample_rate = sample_rate
        self.smoothing_tau = smoothing_tau
        self.peak_hold_decay = peak_hold_decay_db_per_sec
        self.show_axis = show_axis
        self.frame_listeners = []           # callables(db_bins) fed once per frame

        self._window = np.hanning(fft_size).astype(np.float32)
        self.freqs = np.fft.rfftfreq(fft_size, d=1.0 / sample_rate)
        n_bins = len(self.freqs)
        self._full_scale_ref = 32767.0 * float(np.sum(self._window)) / 2.0
        self._min_bin = int(np.searchsorted(self.freqs, DISPLAY_MIN_FREQ))

        self._target_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._display_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._peak_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._noise_floor_db = DB_FLOOR
        self._raw_floor_db = DB_FLOOR
        self._have_data = False
        self._col_map = None

        self.setMinimumHeight(70)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._last_tick = time.perf_counter()
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / fps))

    def _compute(self):
        frame = self.source(self.fft_size)
        n = len(frame)
        if n < 64:
            return False
        if n < self.fft_size:
            padded = np.zeros(self.fft_size, dtype=np.float32)
            padded[-n:] = frame
            frame = padded
        mag = np.abs(np.fft.rfft(frame.astype(np.float32) * self._window))
        db = 20.0 * np.log10(mag / self._full_scale_ref + 1e-12)
        # floor is measured before clipping, otherwise it just reads DB_FLOOR
        self._raw_floor_db = float(np.percentile(db[self._min_bin:], 20))
        np.clip(db, DB_FLOOR, DB_CEIL, out=db)
        self._target_db[:] = db
        self._have_data = True
        return True

    def reset(self):
        self._target_db.fill(DB_FLOOR)
        self._display_db.fill(DB_FLOOR)
        self._peak_db.fill(DB_FLOOR)
        self._have_data = False
        self.update()

    @property
    def dominant_frequency_hz(self) -> float:
        if not self._have_data:
            return 0.0
        idx = self._min_bin + int(np.argmax(self._display_db[self._min_bin:]))
        return float(self.freqs[idx]) if self._display_db[idx] > max(self._noise_floor_db, DB_FLOOR) + 12 else 0.0

    @property
    def target_db_bins(self) -> np.ndarray:
        return self._target_db

    @property
    def peak_frequency_hz(self) -> float:
        if not self._have_data:
            return 0.0
        idx = self._min_bin + int(np.argmax(self._peak_db[self._min_bin:]))
        return float(self.freqs[idx]) if self._peak_db[idx] > max(self._noise_floor_db, DB_FLOOR) + 12 else 0.0

    @property
    def noise_floor_db(self) -> float:
        return float(self._noise_floor_db)

    #animation tick
    def _on_tick(self):
        now = time.perf_counter()
        dt = min(now - self._last_tick, 0.1)
        self._last_tick = now
        if not self.isVisible() or not self._compute():
            return

        for listener in self.frame_listeners:
            listener(self._target_db)

        alpha = 1.0 - np.exp(-dt / self.smoothing_tau)
        self._display_db += (self._target_db - self._display_db) * alpha
        np.maximum(self._target_db, self._peak_db - self.peak_hold_decay * dt, out=self._peak_db)

        current_floor = self._raw_floor_db
        tau = 0.3 if current_floor < self._noise_floor_db else 4.0
        self._noise_floor_db += (current_floor - self._noise_floor_db) * (1.0 - np.exp(-dt / tau))

        self.update()

    #rendering
    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))
        if w <= 0 or h <= 0:
            return
        plot_h = h - (AXIS_H if self.show_axis else 0)

        self._draw_grid(p, w, plot_h)
        if self.show_axis:
            draw_freq_labels(p, w, plot_h + 1, AXIS_H - 2, grid_top=0, grid_bottom=plot_h)

        if not self._have_data:
            return

        if self._col_map is None or self._col_map.n_cols != w:
            self._col_map = ColumnMap(self.freqs, w)
        ys = self._db_to_y(self._col_map.apply(self._display_db), plot_h)
        peak_ys = self._db_to_y(self._col_map.apply(self._peak_db), plot_h)
        xs = np.arange(w, dtype=np.float64)

        line = polygon(xs, ys)
        fill = polygon(np.concatenate([xs, [w - 1, 0]]), np.concatenate([ys, [plot_h, plot_h]]))

        gradient = QtGui.QLinearGradient(0, 0, 0, plot_h)
        top_color = QtGui.QColor(Colors.viz_spectrum)
        top_color.setAlphaF(0.45)
        bottom_color = QtGui.QColor(Colors.viz_spectrum)
        bottom_color.setAlphaF(0.02)
        gradient.setColorAt(0.0, top_color)
        gradient.setColorAt(1.0, bottom_color)
        p.setPen(Qt.NoPen)
        p.setBrush(gradient)
        p.drawPolygon(fill)        # fill without AA: the AA outline on top hides the edge
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_spectrum), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(line)

        peak_color = QtGui.QColor(Colors.viz_spectrum_peak)
        peak_color.setAlphaF(0.7)
        p.setPen(QtGui.QPen(peak_color, 1.0))
        p.drawPolyline(polygon(xs, peak_ys))

        dom = self.dominant_frequency_hz
        if dom > 0:
            x = float(freq_to_x(dom, w))
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_spectrum_peak), 1, Qt.DashLine))
            p.drawLine(QtCore.QPointF(x, 0), QtCore.QPointF(x, plot_h))
            p.setFont(Typography.mono_font(Typography.size_small, QtGui.QFont.DemiBold))
            label = f"{format_hz(round(dom))} Hz"
            tx = x + 6 if x < w - 80 else x - 76
            p.drawText(QtCore.QRectF(tx, 2, 72, 16), Qt.AlignLeft | Qt.AlignVCenter, label)

    def _draw_grid(self, p, w, h):
        p.setFont(Typography.mono_font(Typography.size_micro))
        for db_level in GRID_DB_LINES:
            y = float(self._db_to_y(np.array([db_level], dtype=np.float32), h)[0])
            p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
            p.drawLine(QtCore.QPointF(0, y), QtCore.QPointF(w, y))
            p.setPen(QtGui.QColor(Colors.text_disabled))
            p.drawText(QtCore.QRectF(w - 44, y - 14, 40, 13), Qt.AlignRight | Qt.AlignBottom,
                       f"{db_level} dB")

    @staticmethod
    def _db_to_y(db_values: np.ndarray, h: int) -> np.ndarray:
        t = (db_values - DB_CEIL) / (DB_FLOOR - DB_CEIL)   # 0 at ceil, 1 at floor
        return np.clip(t, 0.0, 1.0) * h
