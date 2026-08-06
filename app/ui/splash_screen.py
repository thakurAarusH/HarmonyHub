from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QEasingCurve, QPropertyAnimation, pyqtSignal

from app.ui.theme import Colors, Typography
from app.config import (
    APP_NAME,
    APP_VERSION,
    APP_AUTHOR,
    APP_GITHUB,
)

STEPS = [
    "Initializing Audio Engine",
    "Connecting ESP32",
    "Loading DSP Pipeline",
    "Preparing Interface",
    "Ready",
]

STEP_DURATION_MS = 420


class SplashScreen(QtWidgets.QWidget):
    

    finished = pyqtSignal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(440, 280)
        self._screen_center()

        self._opacity_effect = QtWidgets.QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._step_index = -1
        self._step_progress = 0.0   # 0..1, drives the progress bar fill

        self._build_ui()

        self._fade_in = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_in.setDuration(320)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.OutCubic)

        self._fade_out = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_out.setDuration(280)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)
        self._fade_out.setEasingCurve(QEasingCurve.InCubic)
        self._fade_out.finished.connect(self._on_fade_out_finished)

        self._progress_anim = QPropertyAnimation(self, b"stepProgress", self)
        self._progress_anim.setDuration(STEP_DURATION_MS)
        self._progress_anim.setEasingCurve(QEasingCurve.OutQuad)

        self._step_timer = QtCore.QTimer(self)
        self._step_timer.timeout.connect(self._auto_advance)

    
    def getStepProgress(self):
        return self._step_progress

    def setStepProgress(self, value):
        self._step_progress = value
        self.update()

    stepProgress = QtCore.pyqtProperty(float, getStepProgress, setStepProgress)

    def _screen_center(self):
        screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            geo = screen.geometry()
            self.move(geo.center() - self.rect().center())

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

    def start(self):
        self.show()
        self._fade_in.start()
        self.advance()   
        self._step_timer.start(STEP_DURATION_MS)

    def advance(self):
        
        if self._step_index >= len(STEPS) - 1:
            return
        self._step_index += 1
        self._progress_anim.stop()
        self._progress_anim.setStartValue(0.0)
        self._progress_anim.setEndValue(1.0)
        self._progress_anim.start()
        self.update()

        if self._step_index == len(STEPS) - 1:
            QtCore.QTimer.singleShot(STEP_DURATION_MS + 180, self._begin_fade_out)
            self._step_timer.stop()

    def _auto_advance(self):
        self.advance()

    def _begin_fade_out(self):
        self._fade_out.start()

    def _on_fade_out_finished(self):
        self.close()
        self.finished.emit()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        rect = QtCore.QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(Colors.bg_base))
        p.drawRoundedRect(rect, 16, 16)

        p.setPen(QtGui.QPen(QtGui.QColor(Colors.border_subtle), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)

        # Title
        title_font = QtGui.QFont()
        title_font.setPixelSize(26)
        title_font.setWeight(QtGui.QFont.Bold)
        p.setFont(title_font)
        p.setPen(QtGui.QColor(Colors.text_primary))
        p.drawText(QtCore.QRectF(0, 92, self.width(), 36), Qt.AlignHCenter, APP_NAME)

        # Version
        ver_font = QtGui.QFont()
        ver_font.setPixelSize(Typography.size_small)
        p.setFont(ver_font)
        p.setPen(QtGui.QColor(Colors.text_tertiary))
        p.drawText(QtCore.QRectF(0, 128, self.width(), 20), Qt.AlignHCenter, f"v{APP_VERSION}")
        
        # Developer
        p.drawText(
            QtCore.QRectF(0, 148, self.width(), 18),
            Qt.AlignHCenter,
            f"Developed by {APP_AUTHOR}"
        )

        # GitHub
        p.drawText(
            QtCore.QRectF(0, 166, self.width(), 18),
            Qt.AlignHCenter,
            APP_GITHUB
        )

        # Status text (current step)
        step_font = QtGui.QFont()
        step_font.setPixelSize(Typography.size_body)
        p.setFont(step_font)
        p.setPen(QtGui.QColor(Colors.text_secondary))
        label = STEPS[self._step_index] if 0 <= self._step_index < len(STEPS) else ""
        if label != "Ready":
            label = f"{label}\u2026"
        p.drawText(QtCore.QRectF(0, 205, self.width(), 24), Qt.AlignHCenter, label)

        
        bar_y = 226
        margin = 60
        bar_w = self.width() - margin * 2
        n = len(STEPS)
        gap = 6
        seg_w = (bar_w - gap * (n - 1)) / n

        for i in range(n):
            x = margin + i * (seg_w + gap)
            bg_rect = QtCore.QRectF(x, bar_y, seg_w, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(Colors.border_subtle))
            p.drawRoundedRect(bg_rect, 1.5, 1.5)

            if i < self._step_index:
                fill = 1.0
            elif i == self._step_index:
                fill = self._step_progress
            else:
                fill = 0.0

            if fill > 0:
                fill_rect = QtCore.QRectF(x, bar_y, seg_w * fill, 3)
                p.setBrush(QtGui.QColor(Colors.accent))
                p.drawRoundedRect(fill_rect, 1.5, 1.5)
