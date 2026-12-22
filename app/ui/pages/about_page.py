from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.config import (
    APP_NAME, APP_VERSION, APP_AUTHOR, APP_DESCRIPTION, APP_GITHUB, APP_ROOT,
    FIRMWARE_VERSION_EXPECTED, SAMPLE_RATE,
)
from app.ui.theme import Colors, Spacing
from app.ui.widgets.cards import SectionCard

PIPELINE = [
    ("INMP441", "I2S MEMS mic, 24-bit @ 16 kHz"),
    ("ESP32", "DC block, anti-alias FIR, decimate to 8 kHz, binary frames"),
    ("USB serial", "921600 baud, ~16 KB/s"),
    ("Audio thread", "Noise reduction, YIN pitch, sound classifier"),
    ("UI", "Waveform, log spectrum, waterfall, tuner, song ID"),
]


class AboutPage(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        hero = SectionCard("About")
        title = QtWidgets.QLabel(APP_NAME)
        title.setStyleSheet("font-size: 34px; font-weight: 700;")
        hero.add(title)
        sub = QtWidgets.QLabel(f"{APP_DESCRIPTION}  ·  v{APP_VERSION}")
        sub.setProperty("variant", "secondary")
        hero.add(sub)
        blurb = QtWidgets.QLabel(
            "Streams live audio from an ESP32 + INMP441 microphone and turns it into a "
            "real-time workspace: waveform, spectrum, spectrogram, an instrument tuner, "
            "a recorder and an offline song identifier, with the OLED on the board "
            "mirroring what the app hears.")
        blurb.setWordWrap(True)
        hero.add(blurb)
        links = QtWidgets.QHBoxLayout()
        gh = QtWidgets.QPushButton("GitHub")
        gh.setProperty("variant", "primary")
        gh.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(APP_GITHUB)))
        docs = QtWidgets.QPushButton("Hardware guide")
        docs.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(f"{APP_ROOT}/docs/HARDWARE.md")))
        links.addWidget(gh)
        links.addWidget(docs)
        links.addStretch(1)
        hero.content_layout().addLayout(links)
        root.addWidget(hero)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(Spacing.md)

        pipe = SectionCard("Signal path")
        for i, (name, desc) in enumerate(PIPELINE):
            line = QtWidgets.QHBoxLayout()
            step = QtWidgets.QLabel(f"{i + 1}")
            step.setFixedWidth(22)
            step.setAlignment(Qt.AlignCenter)
            step.setStyleSheet(f"color: {Colors.accent}; font-weight: 700;")
            n = QtWidgets.QLabel(name)
            n.setFixedWidth(110)
            n.setStyleSheet("font-weight: 600;")
            d = QtWidgets.QLabel(desc)
            d.setProperty("variant", "secondary")
            line.addWidget(step)
            line.addWidget(n)
            line.addWidget(d, 1)
            pipe.content_layout().addLayout(line)
        row.addWidget(pipe, 3)

        facts = SectionCard("Details")
        for k, v in (("Author", APP_AUTHOR), ("App version", APP_VERSION),
                     ("Firmware", FIRMWARE_VERSION_EXPECTED), ("Sample rate", f"{SAMPLE_RATE} Hz"),
                     ("Built with", "Python, PyQt5, NumPy, SciPy"), ("License", "MIT")):
            line = QtWidgets.QHBoxLayout()
            kl = QtWidgets.QLabel(k)
            kl.setProperty("variant", "tertiary")
            line.addWidget(kl)
            line.addStretch(1)
            line.addWidget(QtWidgets.QLabel(v))
            facts.content_layout().addLayout(line)
        row.addWidget(facts, 2)
        root.addLayout(row)
        root.addStretch(1)
