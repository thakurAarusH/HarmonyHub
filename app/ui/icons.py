"""
app/ui/icons.py
================
A small stroke-based icon set (Feather/Lucide-style: clean, geometric,
consistent stroke width) drawn procedurally with QPainter. No .svg or
.png assets to manage — every icon recolors instantly to match the theme
and scales to any size without blur.

Usage:
    icon = Icons.paint(painter, "tuner", rect, color, stroke_width=1.8)

or, to get a QIcon for use in standard Qt widgets:
    qicon = Icons.as_qicon("settings", size=24, color=Colors.text_primary)
"""

from PyQt5 import QtCore, QtGui
from PyQt5.QtCore import QRectF, QPointF

Qt = QtCore.Qt


def _pen(color, width):
    pen = QtGui.QPen(QtGui.QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


class Icons:
    """Each _draw_* method draws into a square, centered coordinate
    space of roughly -12..12 (a 24x24 viewbox, Feather-icon convention),
    which get() then scales/translates to fit the requested rect."""

    @staticmethod
    def names():
        return list(_DRAWERS.keys())

    @staticmethod
    def paint(painter: QtGui.QPainter, name: str, rect: QRectF, color, stroke_width: float = 1.8):
        drawer = _DRAWERS.get(name)
        if drawer is None:
            return
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(_pen(color, stroke_width))
        painter.setBrush(Qt.NoBrush)

        size = min(rect.width(), rect.height())
        scale = size / 24.0
        painter.translate(rect.center())
        painter.scale(scale, scale)
        # drawers work in a -12..12 viewbox centered on origin
        drawer(painter)
        painter.restore()

    @staticmethod
    def as_qicon(name: str, size: int = 24, color: str = "#E8EAED", stroke_width: float = 1.8) -> QtGui.QIcon:
        pixmap = QtGui.QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QtGui.QPainter(pixmap)
        Icons.paint(painter, name, QRectF(0, 0, size, size), color, stroke_width)
        painter.end()
        return QtGui.QIcon(pixmap)


# ─────────────────────────────────────────────────────────────────
#  Icon drawers — each draws in a -12..12 viewbox, origin centered
# ─────────────────────────────────────────────────────────────────

def _activity(p):  # Live Workspace — waveform / pulse
    path = QtGui.QPainterPath()
    path.moveTo(-10, 2)
    path.lineTo(-5, 2)
    path.lineTo(-2.5, -7)
    path.lineTo(1.5, 9)
    path.lineTo(4, 2)
    path.lineTo(10, 2)
    p.drawPath(path)


def _tuner(p):  # Instrument Tuner — dial with needle
    p.drawArc(QRectF(-9, -9, 18, 18), 30 * 16, 120 * 16)
    p.drawLine(QPointF(0, 6), QPointF(3, -6))
    p.drawEllipse(QPointF(0, 6), 1.4, 1.4)
    # tick marks
    for ang_deg in (-60, -30, 0, 30, 60):
        import math
        a = math.radians(ang_deg - 90)
        x1, y1 = 8 * math.cos(a), 8 * math.sin(a)
        x2, y2 = 9.8 * math.cos(a), 9.8 * math.sin(a)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _disc(p):  # Song Identifier — vinyl record
    p.drawEllipse(QPointF(0, 0), 9, 9)
    p.drawEllipse(QPointF(0, 0), 2.4, 2.4)
    p.drawEllipse(QPointF(0, 0), 0.9, 0.9)


def _list(p):  # Recordings — list
    for y in (-6, 0, 6):
        p.drawLine(QPointF(-8, y), QPointF(8, y))
    for y in (-6, 0, 6):
        p.drawEllipse(QPointF(-8, y), 0.1, 0.1)


def _settings(p):  # gear
    import math
    cx, cy, r_in, r_out = 0, 0, 4.6, 9.4
    path = QtGui.QPainterPath()
    teeth = 8
    for i in range(teeth * 2):
        ang = math.radians(i * (360 / (teeth * 2)))
        r = r_out if i % 2 == 0 else r_out - 2.0
        x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    p.drawPath(path)
    p.drawEllipse(QPointF(cx, cy), r_in, r_in)


def _info(p):  # About — info circle
    p.drawEllipse(QPointF(0, 0), 9, 9)
    p.drawLine(QPointF(0, -1), QPointF(0, 5))
    dot = QtGui.QPainterPath()
    dot.addEllipse(QPointF(0, -5), 0.9, 0.9)
    p.fillPath(dot, QtGui.QColor(p.pen().color()))


def _play(p):
    path = QtGui.QPainterPath()
    path.moveTo(-4, -7)
    path.lineTo(-4, 7)
    path.lineTo(8, 0)
    path.closeSubpath()
    p.setBrush(QtGui.QColor(p.pen().color()))
    p.drawPath(path)


def _pause(p):
    p.drawLine(QPointF(-4, -7), QPointF(-4, 7))
    p.drawLine(QPointF(4, -7), QPointF(4, 7))


def _stop(p):
    p.drawRoundedRect(QRectF(-6, -6, 12, 12), 2, 2)


def _record_dot(p):
    p.setBrush(QtGui.QColor(p.pen().color()))
    p.drawEllipse(QPointF(0, 0), 6, 6)


def _trash(p):
    p.drawLine(QPointF(-7, -6), QPointF(7, -6))
    p.drawLine(QPointF(-2.5, -8.5), QPointF(2.5, -8.5))
    path = QtGui.QPainterPath()
    path.moveTo(-5.5, -6)
    path.lineTo(-4.5, 8)
    path.lineTo(4.5, 8)
    path.lineTo(5.5, -6)
    p.drawPath(path)
    p.drawLine(QPointF(-2, -2), QPointF(-1.5, 5))
    p.drawLine(QPointF(2, -2), QPointF(1.5, 5))


def _download(p):
    p.drawLine(QPointF(0, -8), QPointF(0, 4))
    path = QtGui.QPainterPath()
    path.moveTo(-4, 0)
    path.lineTo(0, 4.5)
    path.lineTo(4, 0)
    p.drawPath(path)
    p.drawLine(QPointF(-7, 8), QPointF(7, 8))


def _plug(p):
    p.drawLine(QPointF(-3, -9), QPointF(-3, -3))
    p.drawLine(QPointF(3, -9), QPointF(3, -3))
    p.drawRoundedRect(QRectF(-5, -3, 10, 7), 2, 2)
    p.drawLine(QPointF(0, 4), QPointF(0, 9))


def _chevron_right(p):
    path = QtGui.QPainterPath()
    path.moveTo(-3, -7)
    path.lineTo(4, 0)
    path.lineTo(-3, 7)
    p.drawPath(path)


def _chevron_left(p):
    path = QtGui.QPainterPath()
    path.moveTo(3, -7)
    path.lineTo(-4, 0)
    path.lineTo(3, 7)
    p.drawPath(path)


def _search(p):
    p.drawEllipse(QPointF(-1, -1), 6, 6)
    p.drawLine(QPointF(3.3, 3.3), QPointF(9, 9))


def _mic(p):
    p.drawRoundedRect(QRectF(-3, -9, 6, 12), 3, 3)
    path = QtGui.QPainterPath()
    path.moveTo(-7, -1)
    path.arcTo(QRectF(-7, -7, 14, 14), 180, 180)
    p.drawPath(path)
    p.drawLine(QPointF(0, 7), QPointF(0, 10))
    p.drawLine(QPointF(-4, 10), QPointF(4, 10))


def _upload(p):
    p.drawLine(QPointF(0, -4), QPointF(0, 8))
    path = QtGui.QPainterPath()
    path.moveTo(-4, 0)
    path.lineTo(0, -4.5)
    path.lineTo(4, 0)
    p.drawPath(path)
    p.drawLine(QPointF(-7, 8), QPointF(7, 8))


def _folder(p):
    path = QtGui.QPainterPath()
    path.moveTo(-8, -4)
    path.lineTo(-3, -4)
    path.lineTo(-1, -2)
    path.lineTo(8, -2)
    path.lineTo(8, 7)
    path.lineTo(-8, 7)
    path.closeSubpath()
    p.drawPath(path)


def _check(p):
    path = QtGui.QPainterPath()
    path.moveTo(-6, 0)
    path.lineTo(-1.5, 5)
    path.lineTo(7, -6)
    p.drawPath(path)


def _x_mark(p):
    p.drawLine(QPointF(-6, -6), QPointF(6, 6))
    p.drawLine(QPointF(6, -6), QPointF(-6, 6))


def _minimize_glyph(p):  # title bar minimize — single line
    p.drawLine(QPointF(-5, 0), QPointF(5, 0))


def _maximize_glyph(p):  # title bar maximize — square outline
    p.drawRect(QRectF(-5, -5, 10, 10))


def _restore_glyph(p):  # title bar restore (un-maximize) — overlapping squares
    p.drawRect(QRectF(-5, -3, 8, 8))
    p.drawLine(QPointF(-3, -5), QPointF(5, -5))
    p.drawLine(QPointF(5, -5), QPointF(5, 3))


_DRAWERS = {
    "live":     _activity,
    "tuner":    _tuner,
    "song_id":  _disc,
    "recordings": _list,
    "settings": _settings,
    "about":    _info,
    "play":     _play,
    "pause":    _pause,
    "stop":     _stop,
    "record":   _record_dot,
    "trash":    _trash,
    "download": _download,
    "upload":   _upload,
    "plug":     _plug,
    "chevron_right": _chevron_right,
    "chevron_left":  _chevron_left,
    "search":   _search,
    "mic":      _mic,
    "folder":   _folder,
    "check":    _check,
    "x":        _x_mark,
    "minimize_glyph": _minimize_glyph,
    "maximize_glyph": _maximize_glyph,
    "restore_glyph":  _restore_glyph,
}
