

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QPropertyAnimation, QEasingCurve, pyqtProperty

from app.ui.theme import Colors, Spacing, Radius, Typography


class Card(QtWidgets.QWidget):


    def __init__(self, parent=None, padding: int = Spacing.md, hoverable: bool = True):
        super().__init__(parent)
        self._hoverable = hoverable
        self._elevation = 0.0   # 0..1, animated

        # No QGraphicsDropShadowEffect: it re-renders every child (including
        # the 30-60 fps graphs) offscreen on each frame, which costs a lot of
        # CPU and caused the "QPainter::begin: A paint device can only be
        # painted by one painter at a time" spam. A border + tint reads fine.
        self.setAttribute(Qt.WA_StyledBackground, False)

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
        self.update()

    elevation = pyqtProperty(float, getElevation, setElevation)

    def set_hovered(self, hovered: bool):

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


class SectionCard(Card):
    """Card with an uppercase title row and optional widgets on the right."""

    def __init__(self, title: str, actions=(), parent=None, padding: int = Spacing.md):
        super().__init__(parent, padding=padding, hoverable=False)
        header = QtWidgets.QHBoxLayout()
        header.setSpacing(Spacing.xs)
        self.title_label = QtWidgets.QLabel(title.upper())
        self.title_label.setProperty("variant", "h3")
        header.addWidget(self.title_label)
        header.addStretch(1)
        for w in actions:
            header.addWidget(w)
        self._layout.addLayout(header)
        self._layout.setSpacing(Spacing.xs)

    def add(self, widget, stretch: int = 0):
        self._layout.addWidget(widget, stretch)
        return widget
