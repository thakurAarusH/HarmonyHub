from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.ui.theme import Colors, Spacing, Typography
from app.ui.icons import Icons
from app.ui.nav_rail import NavRail
from app.config import APP_NAME

TITLE_BAR_HEIGHT = 44
RESIZE_MARGIN = 6

NAV_ITEMS = [
    ("live",        "live",        "Live"),
    ("tuner",       "tuner",       "Tuner"),
    ("song_id",     "song_id",     "Song ID"),
    ("recordings",  "recordings",  "Recordings"),
    ("settings",    "settings",    "Settings"),
    ("about",       "about",       "About"),
]

PAGE_TITLES = {
    "live": "Live Workspace",
    "tuner": "Instrument Tuner",
    "song_id": "Song Identifier",
    "recordings": "Recordings",
    "settings": "Settings",
    "about": "About",
}


# ─────────────────────────────────────────────────────────────────
#  Title bar
# ─────────────────────────────────────────────────────────────────
class _TitleBarButton(QtWidgets.QWidget):

    clicked = QtCore.pyqtSignal()

    def __init__(self, icon_name: str, hover_bg: str, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.hover_bg = hover_bg
        self.setFixedSize(46, TITLE_BAR_HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self._hovered = False

    def enterEvent(self, event):
        self._hovered = True
        self.update()

    def leaveEvent(self, event):
        self._hovered = False
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        if self._hovered:
            p.fillRect(self.rect(), QtGui.QColor(self.hover_bg))
        color = Colors.text_primary if self._hovered else Colors.text_secondary
        icon_rect = QtCore.QRectF(0, 0, 14, 14)
        icon_rect.moveCenter(QtCore.QRectF(self.rect()).center())
        Icons.paint(p, self.icon_name, icon_rect, color, stroke_width=1.5)


class TitleBar(QtWidgets.QWidget):

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._win = main_window
        self.setFixedHeight(TITLE_BAR_HEIGHT)
        self._drag_pos = None

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(Spacing.md, 0, 0, 0)
        layout.setSpacing(Spacing.xs)

        wordmark = QtWidgets.QLabel(APP_NAME)
        wordmark_font = QtGui.QFont()
        wordmark_font.setPixelSize(Typography.size_body)
        wordmark_font.setWeight(QtGui.QFont.DemiBold)
        wordmark.setFont(wordmark_font)
        wordmark.setStyleSheet(f"color: {Colors.text_secondary};")
        layout.addWidget(wordmark)

        self.page_label = QtWidgets.QLabel("")
        page_font = QtGui.QFont()
        page_font.setPixelSize(Typography.size_body)
        self.page_label.setFont(page_font)
        self.page_label.setStyleSheet(f"color: {Colors.text_tertiary};")
        layout.addWidget(QtWidgets.QLabel("/"))
        layout.addWidget(self.page_label)

        layout.addStretch(1)

        self.btn_minimize = _TitleBarButton("minimize_glyph", Colors.bg_elevated)
        self.btn_maximize = _TitleBarButton("maximize_glyph", Colors.bg_elevated)
        self.btn_close = _TitleBarButton("x", "#E5484D")

        layout.addWidget(self.btn_minimize)
        layout.addWidget(self.btn_maximize)
        layout.addWidget(self.btn_close)

        self.btn_minimize.clicked.connect(self._win.showMinimized)
        self.btn_maximize.clicked.connect(self._toggle_maximize)
        self.btn_close.clicked.connect(self._win.close)

    def set_page_name(self, name: str):
        self.page_label.setText(name)

    def refresh_maximize_icon(self):

        self.btn_maximize.icon_name = (
            "restore_glyph" if self._win.isMaximized() else "maximize_glyph"
        )
        self.btn_maximize.update()

    def _toggle_maximize(self):
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()
        self.refresh_maximize_icon()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(Colors.bg_base))
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self._win.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            if self._win.isMaximized():

                self._win.showNormal()
            self._win.move(event.globalPos() - self._drag_pos)

    def mouseDoubleClickEvent(self, event):
        self._toggle_maximize()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None


class AnimatedStack(QtWidgets.QStackedWidget):
    def setCurrentIndexAnimated(self, index):
        self.setCurrentIndex(index)



class ComingSoonPage(QtWidgets.QWidget):
    def __init__(self, page_key: str, parent=None):
        super().__init__(parent)
        self.page_key = page_key
        layout = QtWidgets.QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)

        icon_label = QtWidgets.QLabel()
        icon_label.setFixedSize(64, 64)
        pm = QtGui.QPixmap(64, 64)
        pm.fill(Qt.transparent)
        painter = QtGui.QPainter(pm)
        Icons.paint(painter, page_key, QtCore.QRectF(8, 8, 48, 48), Colors.text_tertiary, 1.5)
        painter.end()
        icon_label.setPixmap(pm)
        icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_label)

        title = QtWidgets.QLabel(PAGE_TITLES.get(page_key, page_key.title()))
        title.setProperty("variant", "h2")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        sub = QtWidgets.QLabel("This page failed to load. Check the terminal for the error.")
        sub.setProperty("variant", "secondary")
        sub.setAlignment(Qt.AlignCenter)
        layout.addWidget(sub)



class _ResizeGrip(QtWidgets.QWidget):
    def __init__(self, main_window, edge, cursor, parent=None):
        super().__init__(parent)
        self._win = main_window
        self._edge = edge
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self._win.windowHandle()
            if handle is not None:
                handle.startSystemResize(self._edge)


# ─────────────────────────────────────────────────────────────────
#  Main window
# ─────────────────────────────────────────────────────────────────
class MainWindow(QtWidgets.QWidget):

    def __init__(self, app_state=None):
        super().__init__()
        self.app_state = app_state
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setMinimumSize(1040, 680)
        self.resize(1280, 820)
        self.setWindowTitle(APP_NAME)

        self._pages = {}
        self._build_ui()
        self._build_resize_grips()
        self._build_shortcuts()

        if app_state is not None:
            app_state.connection_changed.connect(self.nav_rail.connection_dot.set_connected)
            self.nav_rail.connection_dot.set_connected(app_state.is_connected)

    def _build_shortcuts(self):
        for i, (key, _, _) in enumerate(NAV_ITEMS, start=1):
            sc = QtWidgets.QShortcut(QtGui.QKeySequence(f"Ctrl+{i}"), self)
            sc.activated.connect(lambda k=key: self.show_page(k))
        QtWidgets.QShortcut(QtGui.QKeySequence("F11"), self,
                            activated=self.title_bar._toggle_maximize)
        if self.app_state is not None:
            QtWidgets.QShortcut(QtGui.QKeySequence("Ctrl+R"), self,
                                activated=self.app_state.toggle_recording)

    def show_page(self, key: str):
        self.nav_rail.set_active(key, animate=True)
        self._on_page_changed(key)

    def _build_ui(self):
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.title_bar = TitleBar(self)
        outer.addWidget(self.title_bar)

        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)

        self.nav_rail = NavRail(NAV_ITEMS)
        self.nav_rail.pageChanged.connect(self._on_page_changed)
        body.addWidget(self.nav_rail)

        self.stack = AnimatedStack()
        self.stack.setObjectName("WorkspaceContainer")
        body.addWidget(self.stack, 1)

        for key, _, _ in NAV_ITEMS:
            page = ComingSoonPage(key)
            self._pages[key] = page
            self.stack.addWidget(page)

        
        first_key = NAV_ITEMS[0][0]
        self.title_bar.set_page_name(PAGE_TITLES[first_key])
        self.stack.setCurrentWidget(self._pages[first_key])

    def _build_resize_grips(self):
        e = Qt.Edge
        specs = [
            ("top", e.TopEdge, Qt.SizeVerCursor),
            ("bottom", e.BottomEdge, Qt.SizeVerCursor),
            ("left", e.LeftEdge, Qt.SizeHorCursor),
            ("right", e.RightEdge, Qt.SizeHorCursor),
            ("top_left", e.TopEdge | e.LeftEdge, Qt.SizeFDiagCursor),
            ("top_right", e.TopEdge | e.RightEdge, Qt.SizeBDiagCursor),
            ("bottom_left", e.BottomEdge | e.LeftEdge, Qt.SizeBDiagCursor),
            ("bottom_right", e.BottomEdge | e.RightEdge, Qt.SizeFDiagCursor),
        ]
        self._grips = {}
        for name, edge, cursor in specs:
            grip = _ResizeGrip(self, edge, cursor, self)
            grip.raise_()
            self._grips[name] = grip
        self._layout_resize_grips()

    def _layout_resize_grips(self):
        m = RESIZE_MARGIN
        w, h = self.width(), self.height()
        g = self._grips
        g["top"].setGeometry(m, 0, w - 2 * m, m)
        g["bottom"].setGeometry(m, h - m, w - 2 * m, m)
        g["left"].setGeometry(0, m, m, h - 2 * m)
        g["right"].setGeometry(w - m, m, m, h - 2 * m)
        g["top_left"].setGeometry(0, 0, m, m)
        g["top_right"].setGeometry(w - m, 0, m, m)
        g["bottom_left"].setGeometry(0, h - m, m, m)
        g["bottom_right"].setGeometry(w - m, h - m, m, m)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_grips"):
            self._layout_resize_grips()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.WindowStateChange:
            self.title_bar.refresh_maximize_icon()

    def _on_page_changed(self, key: str):
        page = self._pages.get(key)
        if page is None:
            return
        self.stack.setCurrentIndexAnimated(self.stack.indexOf(page))
        self.title_bar.set_page_name(PAGE_TITLES.get(key, key))

    def register_page(self, key: str, widget: QtWidgets.QWidget):
        
        old = self._pages.get(key)
        index = self.stack.indexOf(old) if old is not None else -1
        if index >= 0:
            self.stack.removeWidget(old)
            old.deleteLater()
        self.stack.insertWidget(index if index >= 0 else self.stack.count(), widget)
        self._pages[key] = widget
        if self.nav_rail.active_key() == key:
            self.stack.setCurrentWidget(widget)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(Colors.bg_panel))
        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
