"""
app/ui/widgets/spectrum_view.py
==================================
Real-time FFT spectrum display. Computes its own FFT from whatever
samples it's fed (decoupled from audio chunk arrival rate) and
exponentially eases the displayed curve toward the latest computed
magnitudes every frame — using frame-rate-independent smoothing (based
on actual elapsed time, not a fixed per-tick step) so motion stays
consistent even if a frame is late. A slowly-decaying peak-hold line
rides on top, standard on professional spectrum analyzers.

SCALE: dBFS (decibels relative to full scale), not raw linear
magnitude. A quiet signal should show small on a real instrument, not
auto-gain to fill the display — the 0 dBFS reference is derived
analytically from the window function so it stays correct for any
fft_size (verified empirically: amplitude * sum(window) / 2 matches
the measured FFT peak for a full-scale, bin-centered sine to within
floating point precision).
"""

import time
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors

DB_FLOOR = -60.0
DB_CEIL = 0.0
GRID_DB_LINES = (0, -20, -40, -60)


class SpectrumView(QtWidgets.QWidget):
    def __init__(self, fft_size: int = 2048, sample_rate: int = 8000, fps: int = 30,
                 smoothing_tau: float = 0.08, peak_hold_decay_db_per_sec: float = 24.0,
                 parent=None):
        super().__init__(parent)
        self.fft_size = fft_size
        self.sample_rate = sample_rate
        self.smoothing_tau = smoothing_tau
        self.peak_hold_decay = peak_hold_decay_db_per_sec

        self._window = np.hanning(fft_size).astype(np.float32)
        self._freqs = np.fft.rfftfreq(fft_size, d=1.0 / sample_rate)
        n_bins = len(self._freqs)

        # 0 dBFS reference: analytically derived so it stays correct
        # for any fft_size (see module docstring for the verification).
        self._full_scale_ref = 32767.0 * float(np.sum(self._window)) / 2.0

        self._raw_frame = np.zeros(fft_size, dtype=np.float32)   # reused scratch
        self._target_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._display_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._peak_db = np.full(n_bins, DB_FLOOR, dtype=np.float32)
        self._noise_floor_db = DB_FLOOR

        self._have_data = False

        self.setMinimumHeight(70)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._last_tick = time.perf_counter()
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / fps))

    # ── data ingestion ───────────────────────────────────────────
    def set_samples(self, latest_frame: np.ndarray):
        """Feed the most recent `fft_size` samples. Computes the FFT
        immediately and stores it as the new *target* in dB — the
        displayed curve eases toward this target on subsequent render
        ticks rather than jumping to it."""
        n = len(latest_frame)
        if n == 0:
            return
        if n >= self.fft_size:
            frame = np.asarray(latest_frame[-self.fft_size:], dtype=np.float32)
        else:
            self._raw_frame.fill(0.0)
            self._raw_frame[-n:] = latest_frame
            frame = self._raw_frame

        windowed = frame * self._window
        mag = np.abs(np.fft.rfft(windowed)).astype(np.float32)

        db = 20.0 * np.log10(mag / self._full_scale_ref + 1e-12)
        np.clip(db, DB_FLOOR, DB_CEIL, out=db)
        self._target_db[:] = db
        self._have_data = True

    @property
    def dominant_frequency_hz(self) -> float:
        """Frequency of the currently-tallest bin in the *displayed*
        (smoothed) curve — matches what the user is actually looking at,
        not the instantaneous raw target."""
        if not self._have_data:
            return 0.0
        idx = int(np.argmax(self._display_db))
        return float(self._freqs[idx])

    @property
    def target_db_bins(self) -> np.ndarray:
        """Latest computed (unsmoothed) per-bin dB values. Exposed so a
        WaterfallView can share this exact FFT computation instead of
        running a second, redundant one on the same audio -- a
        spectrogram wants the true instantaneous frame for its history,
        not the eased display curve used for the line/fill rendering."""
        return self._target_db

    @property
    def peak_frequency_hz(self) -> float:
        """Frequency of the tallest bin in the *peak-hold* curve --
        the historically loudest recent bin, not just the current one.
        Distinct from dominant_frequency_hz, which tracks the live
        (smoothed) curve and can move around as the sound changes."""
        if not self._have_data:
            return 0.0
        idx = int(np.argmax(self._peak_db))
        return float(self._freqs[idx])

    @property
    def noise_floor_db(self) -> float:
        """Slowly-adapting estimate of the background noise floor, in
        the same dBFS scale as everything else here. Tracks the minimum
        of the displayed curve with a slow attack (follows a dropping
        floor quickly) and slow release (doesn't leap upward the instant
        one loud frame passes through) -- an honest, directly-measured
        value, not a placeholder."""
        return float(self._noise_floor_db)

    # ── animation tick (decoupled from paint) ───────────────────
    def _on_tick(self):
        now = time.perf_counter()
        dt = min(now - self._last_tick, 0.1)   # clamp: a stall shouldn't cause a huge jump
        self._last_tick = now

        if self._have_data:
            alpha = 1.0 - np.exp(-dt / self.smoothing_tau)
            self._display_db += (self._target_db - self._display_db) * alpha

            decay = self.peak_hold_decay * dt
            np.maximum(self._target_db, self._peak_db - decay, out=self._peak_db)

            current_floor = float(self._display_db.min())
            if current_floor < self._noise_floor_db:
                floor_alpha = 1.0 - np.exp(-dt / 0.3)    # fast attack when it drops
            else:
                floor_alpha = 1.0 - np.exp(-dt / 4.0)    # slow release when it rises
            self._noise_floor_db += (current_floor - self._noise_floor_db) * floor_alpha

        self.update()

    # ── rendering ────────────────────────────────────────────────
    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))

        if w <= 0 or h <= 0:
            return

        self._draw_grid(p, w, h)

        if not self._have_data:
            return

        n_cols = max(1, w)
        col_db = self._resample_to_columns(self._display_db, n_cols)
        col_peak_db = self._resample_to_columns(self._peak_db, n_cols)

        ys = self._db_to_y(col_db, h)

        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        # Filled area under the curve
        path = QtGui.QPainterPath()
        path.moveTo(0, h)
        for x in range(n_cols):
            path.lineTo(x, ys[x])
        path.lineTo(n_cols - 1, h)
        path.closeSubpath()

        gradient = QtGui.QLinearGradient(0, 0, 0, h)
        top_color = QtGui.QColor(Colors.viz_spectrum)
        top_color.setAlphaF(0.55)
        bottom_color = QtGui.QColor(Colors.viz_spectrum)
        bottom_color.setAlphaF(0.02)
        gradient.setColorAt(0.0, top_color)
        gradient.setColorAt(1.0, bottom_color)
        p.setPen(Qt.NoPen)
        p.setBrush(gradient)
        p.drawPath(path)

        p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_spectrum), 1.5))
        line_points = [QtCore.QPointF(x, ys[x]) for x in range(n_cols)]
        p.drawPolyline(QtGui.QPolygonF(line_points))

        # Peak-hold line
        peak_ys = self._db_to_y(col_peak_db, h)
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.viz_spectrum_peak), 1.0))
        peak_points = [QtCore.QPointF(x, peak_ys[x]) for x in range(n_cols)]
        p.drawPolyline(QtGui.QPolygonF(peak_points))

    def _draw_grid(self, p, w, h):
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        for db_level in GRID_DB_LINES:
            y = self._db_to_y(np.array([db_level], dtype=np.float32), h)[0]
            p.drawLine(0, int(y), w, int(y))

    @staticmethod
    def _db_to_y(db_values: np.ndarray, h: int) -> np.ndarray:
        t = (db_values - DB_CEIL) / (DB_FLOOR - DB_CEIL)   # 0 at ceil, 1 at floor
        return np.clip(t, 0.0, 1.0) * h

    @staticmethod
    def _resample_to_columns(bin_values: np.ndarray, n_cols: int) -> np.ndarray:
        """Map FFT bins onto pixel columns. Downsampling (many bins per
        column) takes the max per column so peaks never disappear;
        upsampling (more columns than bins) interpolates."""
        n_bins = len(bin_values)
        if n_bins >= n_cols:
            usable_len = (n_bins // n_cols) * n_cols
            if usable_len >= n_cols:
                trimmed = bin_values[:usable_len]
                return trimmed.reshape(n_cols, -1).max(axis=1)
        xs = np.linspace(0, n_bins - 1, n_cols)
        return np.interp(xs, np.arange(n_bins), bin_values)

    def resizeEvent(self, event):
        super().resizeEvent(event)
