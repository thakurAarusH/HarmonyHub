"""
app/ui/widgets/indicators.py
==============================
StatusPill: colored dot + text, with an optional pulsing halo for
in-progress states (connecting, searching) so the UI communicates
what's happening even when nothing else on screen is moving.

ToggleSwitch: animated iOS-style switch for Settings.

AnimatedNumberLabel: a bare animated number for dropping into any
layout (e.g. an inline confidence percentage) — StatTile wraps a
similar mechanism with a label above it; this is the label-less version.
"""

import math

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QPropertyAnimation, QEasingCurve, pyqtProperty, pyqtSignal

from app.ui.theme import Colors, Typography


class StatusPill(QtWidgets.QWidget):
    """variant: 'good' | 'warn' | 'error' | 'neutral'."""

    VARIANTS = {
        "good":    (Colors.status_good, Colors.status_good_bg, Colors.status_good),
        "warn":    (Colors.status_warn, Colors.status_warn_bg, Colors.status_warn),
        "error":   (Colors.status_error, Colors.status_error_bg, Colors.status_error),
        "neutral": (Colors.text_tertiary, Colors.bg_surface, Colors.text_secondary),
    }

    def __init__(self, text: str = "", variant: str = "neutral", pulsing: bool = False, parent=None):
        super().__init__(parent)
        self._text = text
        self._variant = variant if variant in self.VARIANTS else "neutral"
        self._pulsing = False
        self._pulse_phase = 0.0
        self.setFixedHeight(26)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)

        self.set_state(text, variant, pulsing)

    def set_state(self, text: str = None, variant: str = None, pulsing: bool = None):
        if text is not None:
            self._text = text
        if variant is not None and variant in self.VARIANTS:
            self._variant = variant
        if pulsing is not None:
            self._pulsing = pulsing
            if pulsing:
                if not self._timer.isActive():
                    self._timer.start(33)
            else:
                self._timer.stop()
                self._pulse_phase = 0.0
        self.updateGeometry()
        self.update()

    def _tick(self):
        self._pulse_phase += 0.033
        self.update()

    def sizeHint(self):
        fm = QtGui.QFontMetrics(Typography.ui_font(Typography.size_small, QtGui.QFont.DemiBold))
        w = fm.horizontalAdvance(self._text) + 36
        return QtCore.QSize(w, 26)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        dot_color, bg_color, text_color = self.VARIANTS[self._variant]

        rect = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(bg_color))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        cx, cy = 14.0, self.height() / 2.0
        if self._pulsing:
            pulse = (math.sin(self._pulse_phase * 2.4) + 1) / 2
            halo = QtGui.QColor(dot_color)
            halo.setAlphaF(0.15 + 0.25 * pulse)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            r = 6 + 3 * pulse
            p.drawEllipse(QtCore.QPointF(cx, cy), r, r)

        p.setBrush(QtGui.QColor(dot_color))
        p.drawEllipse(QtCore.QPointF(cx, cy), 4, 4)

        p.setPen(QtGui.QColor(text_color))
        p.setFont(Typography.ui_font(Typography.size_small, QtGui.QFont.DemiBold))
        p.drawText(QtCore.QRectF(24, 0, self.width() - 30, self.height()),
                    Qt.AlignVCenter | Qt.AlignLeft, self._text)


class ToggleSwitch(QtWidgets.QWidget):
    """iOS-style animated toggle. Emits toggled(bool) on user click only
    (programmatic set_checked() defaults to silent, matching normal Qt
    widget convention of not re-firing signals on setValue-style calls)."""

    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = checked
        self._thumb_pos = 1.0 if checked else 0.0
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)

        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def getThumbPos(self):
        return self._thumb_pos

    def setThumbPos(self, v):
        self._thumb_pos = v
        self.update()

    thumbPos = pyqtProperty(float, getThumbPos, setThumbPos)

    def is_checked(self) -> bool:
        return self._checked

    def set_checked(self, checked: bool, emit: bool = False):
        if checked == self._checked:
            return
        self._checked = checked
        self._anim.stop()
        self._anim.setStartValue(self._thumb_pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()
        if emit:
            self.toggled.emit(checked)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.set_checked(not self._checked, emit=True)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        off_c = QtGui.QColor(Colors.border_strong)
        on_c = QtGui.QColor(Colors.accent)
        t = self._thumb_pos
        track = QtGui.QColor(
            int(off_c.red() + (on_c.red() - off_c.red()) * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue() + (on_c.blue() - off_c.blue()) * t),
        )
        rect = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        thumb_d = rect.height() - 4
        thumb_x = 2 + t * (rect.width() - thumb_d - 4)
        p.setBrush(QtGui.QColor("#FFFFFF"))
        p.drawEllipse(QtCore.QRectF(thumb_x, 2, thumb_d, thumb_d))


class AnimatedNumberLabel(QtWidgets.QWidget):
    """A bare animated number — for an inline value (e.g. a confidence
    percentage) with no label/card chrome of its own."""

    def __init__(self, decimals: int = 0, suffix: str = "", size: int = 20,
                 color: str = None, parent=None):
        super().__init__(parent)
        self.decimals = decimals
        self.suffix = suffix
        self.color = color or Colors.text_primary
        self.font_size = size
        self._display_value = 0.0
        self.setMinimumHeight(size + 6)

        self._anim = QPropertyAnimation(self, b"displayValue", self)
        self._anim.setDuration(280)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def getDisplayValue(self):
        return self._display_value

    def setDisplayValue(self, v):
        self._display_value = v
        self.update()

    displayValue = pyqtProperty(float, getDisplayValue, setDisplayValue)

    def set_value(self, value: float, animate: bool = True):
        # See cards.StatTile.set_value for why this cast matters --
        # QPropertyAnimation doesn't reliably handle numpy scalar types.
        value = float(value)
        if animate:
            self._anim.stop()
            self._anim.setStartValue(self._display_value)
            self._anim.setEndValue(value)
            self._anim.start()
        else:
            self._anim.stop()
            self._display_value = value
            self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(QtGui.QColor(self.color))
        p.setFont(Typography.mono_font(self.font_size, QtGui.QFont.DemiBold))
        text = f"{self._display_value:.{self.decimals}f}{self.suffix}"
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, text)
