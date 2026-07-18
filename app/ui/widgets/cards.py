"""
app/ui/widgets/cards.py
=========================
Card: the rounded, softly-shadowed container everything else sits
inside. Elevates smoothly on hover — one of the concrete asks from the
brief ("cards elevate on hover").

StatTile: label + a big animated numeric readout + optional unit. Used
for Peak Frequency, Noise Floor, CPU%, Frame Rate, Latency, etc. The
number interpolates smoothly when it changes rather than jumping —
"nothing should instantly appear or disappear."
"""

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QPropertyAnimation, QEasingCurve, pyqtProperty

from app.ui.theme import Colors, Spacing, Radius, Typography


class Card(QtWidgets.QWidget):
    """Rounded container with a soft shadow that grows on hover. Use
    `.content_layout()` to get a QVBoxLayout to add children to."""

    def __init__(self, parent=None, padding: int = Spacing.md, hoverable: bool = True):
        super().__init__(parent)
        self._hoverable = hoverable
        self._elevation = 0.0   # 0..1, animated

        self._shadow = QtWidgets.QGraphicsDropShadowEffect(self)
        self._shadow.setColor(Colors.shadow_color)
        self._shadow.setOffset(0, 2)
        self._shadow.setBlurRadius(8)
        self.setGraphicsEffect(self._shadow)

        self._elevation_anim = QPropertyAnimation(self, b"elevation", self)
        self._elevation_anim.setDuration(180)
        self._elevation_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._layout = QtWidgets.QVBoxLayout(self)
        self._layout.setContentsMargins(padding, padding, padding, padding)

    def content_layout(self) -> QtWidgets.QVBoxLayout:
        return self._layout

    # ── animated property: elevation ────────────────────────────
    def getElevation(self):
        return self._elevation

    def setElevation(self, v):
        self._elevation = max(0.0, min(1.0, v))
        self._shadow.setBlurRadius(8 + 16 * self._elevation)
        self._shadow.setOffset(0, 2 + 6 * self._elevation)
        self.update()

    elevation = pyqtProperty(float, getElevation, setElevation)

    def set_hovered(self, hovered: bool):
        """Exposed so a parent list/grid can force-hover a card
        programmatically (e.g. keyboard focus), not just mouse enter."""
        self._animate_elevation(1.0 if hovered else 0.0)

    def enterEvent(self, event):
        if self._hoverable:
            self._animate_elevation(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self._hoverable:
            self._animate_elevation(0.0)
        super().leaveEvent(event)

    def _animate_elevation(self, target: float):
        self._elevation_anim.stop()
        self._elevation_anim.setStartValue(self._elevation)
        self._elevation_anim.setEndValue(target)
        self._elevation_anim.start()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        base = QtGui.QColor(Colors.bg_surface)
        hover = QtGui.QColor(Colors.bg_elevated)
        t = self._elevation
        bg = QtGui.QColor(
            int(base.red() + (hover.red() - base.red()) * t),
            int(base.green() + (hover.green() - base.green()) * t),
            int(base.blue() + (hover.blue() - base.blue()) * t),
        )
        rect = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, Radius.lg, Radius.lg)

        border = QtGui.QColor(Colors.border_strong if t > 0.4 else Colors.border_subtle)
        p.setPen(QtGui.QPen(border, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, Radius.lg, Radius.lg)


class StatTile(QtWidgets.QWidget):
    """One labeled metric with a smoothly-animated numeric readout.
    set_value() interpolates by default; pass animate=False for the
    very first value on load (nothing to animate *from* yet)."""

    def __init__(self, label: str, unit: str = "", decimals: int = 1,
                 accent: str = None, parent=None):
        super().__init__(parent)
        self.label_text = label
        self.unit = unit
        self.decimals = decimals
        self.accent = accent or Colors.text_primary
        self._value = 0.0
        self._display_value = 0.0
        self.setMinimumHeight(58)
        self.setMinimumWidth(90)

        self._anim = QPropertyAnimation(self, b"displayValue", self)
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def getDisplayValue(self):
        return self._display_value

    def setDisplayValue(self, v):
        self._display_value = v
        self.update()

    displayValue = pyqtProperty(float, getDisplayValue, setDisplayValue)

    def set_value(self, value: float, animate: bool = True):
        # QPropertyAnimation doesn't reliably accept numpy scalar types
        # (e.g. numpy.float64 from a DSP computation) as an end value --
        # it can silently fail to register, logging "starting an
        # animation without end value" instead of raising. Cheap enough
        # to always cast defensively at this boundary.
        value = float(value)
        self._value = value
        if animate:
            self._anim.stop()
            self._anim.setStartValue(self._display_value)
            self._anim.setEndValue(value)
            self._anim.start()
        else:
            self._anim.stop()
            self._display_value = value
            self.update()

    def value(self) -> float:
        return self._value

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        p.setPen(QtGui.QColor(Colors.text_tertiary))
        p.setFont(Typography.ui_font(Typography.size_micro + 1, QtGui.QFont.DemiBold))
        p.drawText(QtCore.QRectF(0, 0, self.width(), 16), Qt.AlignLeft, self.label_text.upper())

        p.setPen(QtGui.QColor(self.accent))
        p.setFont(Typography.mono_font(22, QtGui.QFont.DemiBold))
        text = f"{self._display_value:.{self.decimals}f}"
        if self.unit:
            text += f" {self.unit}"
        p.drawText(QtCore.QRectF(0, 18, self.width(), 32), Qt.AlignLeft | Qt.AlignVCenter, text)
