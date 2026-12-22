from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QRect, QEasingCurve, QPropertyAnimation, pyqtSignal

from app.ui.theme import Colors, Spacing, Typography, Radius
from app.ui.icons import Icons

RAIL_WIDTH = 92
ITEM_HEIGHT = 72


class _NavItem(QtWidgets.QWidget):

    clicked = pyqtSignal()

    def __init__(self, icon_name: str, label: str, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.label = label
        self.setFixedHeight(ITEM_HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self._is_active = False
        self._hover_opacity = 0.0

        self._hover_anim = QPropertyAnimation(self, b"hoverOpacity", self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)


    def getHoverOpacity(self):
        return self._hover_opacity

    def setHoverOpacity(self, value):
        self._hover_opacity = value
        self.update()

    hoverOpacity = QtCore.pyqtProperty(float, getHoverOpacity, setHoverOpacity)

    def set_active(self, active: bool):
        self._is_active = active
        self.update()

    def enterEvent(self, event):
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_opacity)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

    def leaveEvent(self, event):
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_opacity)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        rect = self.rect()


        if self._hover_opacity > 0.001 and not self._is_active:
            glow_color = QtGui.QColor(Colors.bg_surface)
            glow_color.setAlphaF(0.7 * self._hover_opacity)
            p.setPen(Qt.NoPen)
            p.setBrush(glow_color)
            pad = 8
            p.drawRoundedRect(rect.adjusted(pad, 4, -pad, -4), Radius.md, Radius.md)


        icon_color = Colors.text_primary if self._is_active else Colors.text_secondary
        icon_rect = QtCore.QRectF(0, 12, self.width(), 24)
        icon_rect.moveLeft((self.width() - 24) / 2)
        Icons.paint(p, self.icon_name, icon_rect, icon_color, stroke_width=1.8)


        p.setPen(QtGui.QColor(Colors.text_primary if self._is_active else Colors.text_tertiary))
        font = QtGui.QFont()
        font.setFamily("Inter")
        font.setPixelSize(Typography.size_micro + 1)
        font.setWeight(QtGui.QFont.DemiBold if self._is_active else QtGui.QFont.Normal)
        p.setFont(font)
        label_rect = QRect(0, 42, self.width(), 20)
        p.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop, self.label)


class _LogoMark(QtWidgets.QWidget):
    """Rounded tile with a small waveform glyph."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        size = 40
        rect = QtCore.QRectF((self.width() - size) / 2, 2, size, size)
        grad = QtGui.QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QtGui.QColor(Colors.accent))
        grad.setColorAt(1.0, QtGui.QColor(Colors.viz_waveform))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(rect, 11, 11)
        pen = QtGui.QPen(QtGui.QColor(Colors.bg_void), 2.4)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        heights = (0.25, 0.55, 0.9, 0.55, 0.75, 0.35)
        cx0 = rect.left() + 9
        step = (size - 18) / (len(heights) - 1)
        for i, hgt in enumerate(heights):
            x = cx0 + i * step
            half = hgt * (size * 0.32)
            p.drawLine(QtCore.QPointF(x, rect.center().y() - half),
                       QtCore.QPointF(x, rect.center().y() + half))


class _ConnectionDot(QtWidgets.QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(RAIL_WIDTH, 40)
        self._connected = False
        self._pulse = 0.0

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._t = 0.0

    def set_connected(self, connected: bool):
        self._connected = connected
        self.setToolTip("Audio source connected" if connected else "No audio source")
        if connected:
            self._timer.start(33)
        else:
            self._timer.stop()
        self.update()

    def _tick(self):
        import math
        self._t += 0.033
        self._pulse = (math.sin(self._t * 2.4) + 1) / 2
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        cx, cy = self.width() / 2, self.height() / 2

        if self._connected:
            base = QtGui.QColor(Colors.status_good)
            halo_alpha = 0.15 + 0.20 * self._pulse
            halo = QtGui.QColor(Colors.status_good)
            halo.setAlphaF(halo_alpha)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            r = 9 + 3 * self._pulse
            p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
        else:
            base = QtGui.QColor(Colors.text_disabled)

        p.setBrush(base)
        p.drawEllipse(QtCore.QPointF(cx, cy), 4, 4)


class NavRail(QtWidgets.QWidget):

    pageChanged = pyqtSignal(str)

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setFixedWidth(RAIL_WIDTH)
        self.setObjectName("NavRail")
        self._items = {}       # key -> _NavItem
        self._order = [key for key, _, _ in items]
        self._active_key = None

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, Spacing.md, 0, Spacing.sm)
        layout.setSpacing(0)


        layout.addWidget(_LogoMark(self))
        layout.addSpacing(Spacing.md)

        for key, icon_name, label in items:
            item = _NavItem(icon_name, label, self)
            item.clicked.connect(lambda k=key: self._on_item_clicked(k))
            layout.addWidget(item)
            self._items[key] = item

        layout.addStretch(1)

        self.connection_dot = _ConnectionDot(self)
        layout.addWidget(self.connection_dot)


        self._indicator = QtWidgets.QWidget(self)
        self._indicator.setStyleSheet(
            f"background-color: {Colors.accent}; border-radius: 2px;"
        )
        self._indicator.setFixedWidth(3)
        self._indicator.resize(3, ITEM_HEIGHT - 20)
        self._indicator.move(0, -100)  # parked off-screen until first activation
        self._indicator_anim = QPropertyAnimation(self._indicator, b"pos", self)
        self._indicator_anim.setDuration(260)
        self._indicator_anim.setEasingCurve(QEasingCurve.OutCubic)

        if self._order:

            QtCore.QTimer.singleShot(0, lambda: self.set_active(self._order[0], animate=False))

    def _on_item_clicked(self, key):
        self.set_active(key, animate=True)
        self.pageChanged.emit(key)

    def set_active(self, key: str, animate: bool = True):
        if key not in self._items:
            return
        for k, item in self._items.items():
            item.set_active(k == key)
        self._active_key = key

        target_item = self._items[key]
        target_y = target_item.y() + 10
        target_pos = QtCore.QPoint(0, target_y)

        if animate:
            self._indicator_anim.stop()
            self._indicator_anim.setStartValue(self._indicator.pos())
            self._indicator_anim.setEndValue(target_pos)
            self._indicator_anim.start()
        else:
            self._indicator.move(target_pos)

    def active_key(self):
        return self._active_key

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(Colors.bg_base))

        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
