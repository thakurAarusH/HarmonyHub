"""
app/ui/nav_rail.py
====================
The left navigation rail. Icon + label stacked vertically, VS-Code-adjacent
but with a smoothly sliding selection pill (QPropertyAnimation on geometry)
and a soft hover glow per item. A small pulsing connection dot lives in the
footer so the rail always communicates hardware state, even when idle.
"""

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QRect, QEasingCurve, QPropertyAnimation, pyqtSignal

from app.ui.theme import Colors, Spacing, Typography, Radius
from app.ui.icons import Icons

RAIL_WIDTH = 92
ITEM_HEIGHT = 72


class _NavItem(QtWidgets.QWidget):
    """One clickable entry: icon above a small label. Paints its own
    hover glow (opacity-animated) — the parent rail owns the selection
    pill separately so it can slide smoothly *across* items."""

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

    # ── animated property: hoverOpacity ─────────────────────────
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

        # Hover glow (soft rounded rect, fades in/out)
        if self._hover_opacity > 0.001 and not self._is_active:
            glow_color = QtGui.QColor(Colors.bg_surface)
            glow_color.setAlphaF(0.7 * self._hover_opacity)
            p.setPen(Qt.NoPen)
            p.setBrush(glow_color)
            pad = 8
            p.drawRoundedRect(rect.adjusted(pad, 4, -pad, -4), Radius.md, Radius.md)

        # Icon
        icon_color = Colors.text_primary if self._is_active else Colors.text_secondary
        icon_rect = QtCore.QRectF(0, 12, self.width(), 24)
        icon_rect.moveLeft((self.width() - 24) / 2)
        Icons.paint(p, self.icon_name, icon_rect, icon_color, stroke_width=1.8)

        # Label
        p.setPen(QtGui.QColor(Colors.text_primary if self._is_active else Colors.text_tertiary))
        font = QtGui.QFont()
        font.setFamily("Inter")
        font.setPixelSize(Typography.size_micro + 1)
        font.setWeight(QtGui.QFont.DemiBold if self._is_active else QtGui.QFont.Normal)
        p.setFont(font)
        label_rect = QRect(0, 42, self.width(), 20)
        p.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop, self.label)


class _ConnectionDot(QtWidgets.QWidget):
    """Small pulsing dot in the rail footer. Green + slow pulse when
    connected, dim red + steady when not — never just static/frozen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(RAIL_WIDTH, 40)
        self._connected = False
        self._pulse = 0.0

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        self._t = 0.0

    def set_connected(self, connected: bool):
        self._connected = connected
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
    """items: list of (key, icon_name, label) tuples, in display order."""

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

        # Wordmark
        logo = QtWidgets.QLabel("H")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedHeight(40)
        logo_font = QtGui.QFont()
        logo_font.setPixelSize(20)
        logo_font.setWeight(QtGui.QFont.Bold)
        logo.setFont(logo_font)
        logo.setStyleSheet(f"color: {Colors.accent};")
        layout.addWidget(logo)
        layout.addSpacing(Spacing.md)

        for key, icon_name, label in items:
            item = _NavItem(icon_name, label, self)
            item.clicked.connect(lambda k=key: self._on_item_clicked(k))
            layout.addWidget(item)
            self._items[key] = item

        layout.addStretch(1)

        self.connection_dot = _ConnectionDot(self)
        layout.addWidget(self.connection_dot)

        # Selection indicator — a separate sibling widget so it can slide
        # smoothly *across* items instead of snapping between them.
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
            # Position instantly (no slide) for the initial state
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
        # right border
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
