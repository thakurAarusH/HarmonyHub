"""
app/ui/widgets/waterfall_view.py
===================================
Continuously-scrolling spectrogram. New spectrum data appears at the
top and existing history scrolls down — never resets, never redraws
history that hasn't changed.

PERFORMANCE DESIGN:
The pixel buffer is a single persistent numpy uint8 array (rows, cols,
4), allocated once. Each new frame shifts existing rows down via
in-place slice assignment (numpy handles the overlapping memmove
correctly — verified empirically before writing this) and writes one
new row at the top. A QImage is created fresh each paint call, but
that's just a lightweight view over the *same* memory — no pixel data
is copied. The magnitude-to-color mapping goes through a 256-entry
lookup table computed once at construction, not recomputed per pixel
per frame.

Byte order note: Format_RGB32 stores bytes as [B, G, R, X] in memory on
this platform (verified empirically, not assumed) — the LUT is built
in that order directly so no per-pixel channel swizzling is needed.
"""

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors

LUT_SIZE = 256


def _build_colormap_lut() -> np.ndarray:
    """Precompute a (256, 4) uint8 lookup table interpolating through
    the theme's waterfall color stops, in [B, G, R, X] byte order to
    match Format_RGB32's in-memory layout on this platform."""
    stops_hex = [Colors.viz_waterfall_lo, Colors.viz_waterfall_mid,
                 Colors.viz_waterfall_hi, Colors.viz_waterfall_peak]
    stops_rgb = [QtGui.QColor(h) for h in stops_hex]
    n_stops = len(stops_rgb)

    lut = np.zeros((LUT_SIZE, 4), dtype=np.uint8)
    for i in range(LUT_SIZE):
        t = i / (LUT_SIZE - 1)
        pos = t * (n_stops - 1)
        idx = min(int(pos), n_stops - 2)
        frac = pos - idx
        c0, c1 = stops_rgb[idx], stops_rgb[idx + 1]
        r = c0.red() + (c1.red() - c0.red()) * frac
        g = c0.green() + (c1.green() - c0.green()) * frac
        b = c0.blue() + (c1.blue() - c0.blue()) * frac
        lut[i, 0] = int(b)   # B
        lut[i, 1] = int(g)   # G
        lut[i, 2] = int(r)   # R
        lut[i, 3] = 255      # X
    return lut


class WaterfallView(QtWidgets.QWidget):
    def __init__(self, n_bins: int = 256, history_rows: int = 120, fps: int = 20,
                 db_floor: float = -60.0, db_ceil: float = 0.0, parent=None):
        super().__init__(parent)
        self.n_bins = n_bins
        self.history_rows = history_rows
        self.db_floor = db_floor
        self.db_ceil = db_ceil

        self._lut = _build_colormap_lut()

        # Persistent pixel buffer -- allocated once, mutated in place
        # every frame. Shape: (rows, cols, 4) matching Format_RGB32.
        self._pixels = np.zeros((history_rows, n_bins, 4), dtype=np.uint8)
        self._pixels[..., :3] = self._lut[0, :3]   # start filled with the "quiet" color
        self._pixels[..., 3] = 255

        self._pending_row_db = None   # set by push_spectrum, consumed on next tick

        self.setMinimumHeight(80)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / fps))

    # ── data ingestion ───────────────────────────────────────────
    def push_spectrum(self, bin_db: np.ndarray):
        """Provide the latest per-bin dB values. Resampled to n_bins
        automatically if the length doesn't match. Only the *latest*
        call before the next tick takes effect — intentional, since the
        waterfall renders at its own fixed rate and doesn't need every
        single FFT frame if they arrive faster than the display does.

        Stores a copy: callers commonly pass a live array (e.g.
        SpectrumView's target_db_bins) that gets mutated in place on
        its own next update, and holding a bare reference to that would
        mean whatever's rendered depends on exactly when this tick
        happens to fire relative to the caller's next mutation."""
        if len(bin_db) != self.n_bins:
            bin_db = self._resample(bin_db, self.n_bins)
        else:
            bin_db = bin_db.copy()
        self._pending_row_db = bin_db

    @staticmethod
    def _resample(values: np.ndarray, n_out: int) -> np.ndarray:
        n_in = len(values)
        if n_in == n_out:
            return values
        xs = np.linspace(0, n_in - 1, n_out)
        return np.interp(xs, np.arange(n_in), values)

    # ── scroll + colorize on our own fixed tick, not on data arrival ──
    def _on_tick(self):
        if self._pending_row_db is None:
            return
        row_db = self._pending_row_db
        self._pending_row_db = None

        t = (row_db - self.db_floor) / (self.db_ceil - self.db_floor)
        t = np.clip(t, 0.0, 1.0)
        indices = (t * (LUT_SIZE - 1)).astype(np.int32)
        new_row_colors = self._lut[indices]   # (n_bins, 4)

        # Scroll existing rows down by one (verified-safe overlapping
        # in-place shift), then write the new row at the top.
        self._pixels[1:] = self._pixels[:-1]
        self._pixels[0] = new_row_colors

        self.update()

    def clear(self):
        self._pixels[..., :3] = self._lut[0, :3]
        self._pixels[..., 3] = 255
        self.update()

    # ── rendering ────────────────────────────────────────────────
    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return

        # Wrap the persistent numpy buffer as a QImage -- this does NOT
        # copy pixel data, it's a view over the same memory.
        bytes_per_line = self._pixels.strides[0]
        img = QtGui.QImage(self._pixels.data, self.n_bins, self.history_rows,
                            bytes_per_line, QtGui.QImage.Format_RGB32)

        # Scale to the widget's current size. One drawImage call
        # regardless of history_rows/n_bins, so this stays cheap.
        p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
        p.drawImage(QtCore.QRect(0, 0, w, h), img)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # No buffer resize needed -- drawImage scales the fixed-size
        # pixel buffer to whatever the widget's current size is.
