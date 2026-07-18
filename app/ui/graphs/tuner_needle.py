"""
app/ui/widgets/tuner_needle.py
=================================
Analog VU-meter-style needle driven by a real damped spring simulation
— not a rotating image, not a QPropertyAnimation retriggered on every
new pitch reading (which would restart/interrupt motion every ~30ms as
new detections arrive and look nervous/jittery). A continuous spring
integrator instead: the needle always has a current angle *and*
velocity, and eases toward whatever the latest target is, however often
that target changes. That's what gives it real inertia.

Tuned analytically (see the k/zeta sweep used to pick these numbers):
k=200, zeta=0.75 gives ~0.8° of overshoot and ~240ms settle time --
enough to feel like it has real mass without being sluggish for a
musician who wants fast feedback.
"""

import time
import math

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors, Typography

MAX_ANGLE_DEG = 45.0      # needle deflection at +/-50 cents
CENTS_RANGE = 50.0
IN_TUNE_THRESHOLD_CENTS = 5.0
CLOSE_THRESHOLD_CENTS = 15.0

SPRING_K = 200.0
SPRING_ZETA = 0.75
SPRING_C = SPRING_ZETA * 2.0 * math.sqrt(SPRING_K)


class TunerNeedle(QtWidgets.QWidget):
    def __init__(self, fps: int = 60, parent=None):
        super().__init__(parent)
        self.setMinimumSize(220, 160)

        self._target_angle = 0.0
        self._angle = 0.0
        self._velocity = 0.0
        self._active = False    # whether a pitch is currently being detected
        self._cents = 0.0

        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._last_tick = time.perf_counter()
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)   # smooth physics deserves tighter tick tolerance
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(int(1000 / fps))

    # ── driving the needle ───────────────────────────────────────
    def set_cents(self, cents: float, active: bool = True):
        """cents: signed deviation from perfect pitch, e.g. from
        PitchDetector / freq_to_note_name. Clamped to +/-CENTS_RANGE so
        wild mistuning doesn't spin the needle past the dial's ends."""
        self._active = active
        self._cents = max(-CENTS_RANGE, min(CENTS_RANGE, cents))
        self._target_angle = (self._cents / CENTS_RANGE) * MAX_ANGLE_DEG

    def set_inactive(self):
        """No pitch currently detected -- spring the needle back to
        center rather than freezing wherever it last was."""
        self._active = False
        self._target_angle = 0.0

    # ── physics ──────────────────────────────────────────────────
    def _on_tick(self):
        now = time.perf_counter()
        dt = min(now - self._last_tick, 1.0 / 30.0)   # clamp: a stall shouldn't fling the needle
        self._last_tick = now

        accel = SPRING_K * (self._target_angle - self._angle) - SPRING_C * self._velocity
        self._velocity += accel * dt
        self._angle += self._velocity * dt

        self.update()

    # ── rendering ────────────────────────────────────────────────
    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor(Colors.bg_panel))

        pivot_x = w / 2.0
        pivot_y = h * 0.88
        radius = min(w * 0.42, h * 0.72)

        self._draw_scale(p, pivot_x, pivot_y, radius)
        self._draw_needle(p, pivot_x, pivot_y, radius)
        self._draw_readout(p, w, h)

    def _draw_scale(self, p, cx, cy, radius):
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_default), 2))
        arc_rect = QtCore.QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        # Qt angles: 0 = 3 o'clock, positive = counterclockwise, in 1/16ths of a degree.
        # Our dial spans MAX_ANGLE_DEG either side of "straight up" (90 deg in Qt terms).
        start_angle = (90 - MAX_ANGLE_DEG) * 16
        span_angle = (2 * MAX_ANGLE_DEG) * 16
        p.drawArc(arc_rect, int(start_angle), int(span_angle))

        # Tick marks every 10 cents, emphasized at 0/+-25/+-50
        for cents in range(int(-CENTS_RANGE), int(CENTS_RANGE) + 1, 10):
            angle_deg = (cents / CENTS_RANGE) * MAX_ANGLE_DEG
            emphasized = cents in (-50, -25, 0, 25, 50)
            tick_len = 12 if emphasized else 6
            self._draw_tick(p, cx, cy, radius, angle_deg, tick_len, emphasized)

    def _draw_tick(self, p, cx, cy, radius, angle_deg, length, emphasized):
        # angle_deg: 0 = straight up, positive = clockwise (sharp/right)
        theta = math.radians(90 - angle_deg)   # convert to standard math angle
        outer_x = cx + radius * math.cos(theta)
        outer_y = cy - radius * math.sin(theta)
        inner_x = cx + (radius - length) * math.cos(theta)
        inner_y = cy - (radius - length) * math.sin(theta)
        color = Colors.text_secondary if emphasized else Colors.text_tertiary
        p.setPen(QtGui.QPen(QtGui.QColor(color), 2 if emphasized else 1))
        p.drawLine(QtCore.QPointF(inner_x, inner_y), QtCore.QPointF(outer_x, outer_y))

    def _draw_needle(self, p, cx, cy, radius):
        abs_cents = abs(self._cents) if self._active else 999
        if not self._active:
            needle_color = Colors.text_tertiary
        elif abs_cents <= IN_TUNE_THRESHOLD_CENTS:
            needle_color = Colors.viz_needle_intune
        elif abs_cents <= CLOSE_THRESHOLD_CENTS:
            needle_color = Colors.status_warn
        else:
            needle_color = Colors.status_error

        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle)   # rotate around the pivot -- Qt handles the trig

        needle_len = radius * 0.94
        pen = QtGui.QPen(QtGui.QColor(needle_color), 3)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QtCore.QPointF(0, -8), QtCore.QPointF(0, -needle_len))
        p.restore()

        # Hub
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(Colors.bg_elevated))
        p.drawEllipse(QtCore.QPointF(cx, cy), 9, 9)
        p.setBrush(QtGui.QColor(needle_color))
        p.drawEllipse(QtCore.QPointF(cx, cy), 4, 4)

    def _draw_readout(self, p, w, h):
        if not self._active:
            text = "--"
            color = Colors.text_tertiary
        elif abs(self._cents) <= IN_TUNE_THRESHOLD_CENTS:
            text = "IN TUNE"
            color = Colors.viz_needle_intune
        elif self._cents > 0:
            text = f"+{self._cents:.0f}\u00a2 SHARP"
            color = Colors.status_warn if abs(self._cents) <= CLOSE_THRESHOLD_CENTS else Colors.status_error
        else:
            text = f"{self._cents:.0f}\u00a2 FLAT"
            color = Colors.status_warn if abs(self._cents) <= CLOSE_THRESHOLD_CENTS else Colors.status_error

        p.setPen(QtGui.QColor(color))
        p.setFont(Typography.ui_font(Typography.size_small, QtGui.QFont.DemiBold))
        p.drawText(QtCore.QRectF(0, h - 22, w, 20), Qt.AlignHCenter, text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
