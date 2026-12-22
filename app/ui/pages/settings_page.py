from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from app.state import AppState
from app.config import LOGS_DIR, RECORDINGS_DIR, FIRMWARE_VERSION_EXPECTED
from app.core.serial_link import list_serial_ports
from app.workers.audio_engine import DEMO_PORT
from app.ui.theme import Spacing
from app.ui.widgets.cards import SectionCard
from app.ui.widgets.indicators import ToggleSwitch
from app.ui.widgets.connection_pill import ConnectionPill

BAUD_RATES = [921600, 460800, 230400, 115200]


def _setting_row(title: str, description: str, control: QtWidgets.QWidget) -> QtWidgets.QWidget:
    row = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(0, Spacing.xs, 0, Spacing.xs)
    text = QtWidgets.QVBoxLayout()
    text.setSpacing(2)
    t = QtWidgets.QLabel(title)
    text.addWidget(t)
    if description:
        d = QtWidgets.QLabel(description)
        d.setProperty("variant", "tertiary")
        d.setWordWrap(True)
        text.addWidget(d)
    layout.addLayout(text, 1)
    layout.addWidget(control, 0, Qt.AlignVCenter)
    return row


class _InfoGrid(QtWidgets.QWidget):
    def __init__(self, keys, parent=None):
        super().__init__(parent)
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(Spacing.lg)
        grid.setVerticalSpacing(Spacing.xxs)
        self.values = {}
        for i, key in enumerate(keys):
            k = QtWidgets.QLabel(key)
            k.setProperty("variant", "tertiary")
            v = QtWidgets.QLabel("-")
            v.setProperty("variant", "mono")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.setWordWrap(True)
            grid.addWidget(k, i, 0, Qt.AlignTop)
            grid.addWidget(v, i, 1)
            self.values[key] = v
        grid.setColumnStretch(1, 1)

    def set(self, key, text):
        self.values[key].setText(str(text))


class SettingsPage(QtWidgets.QWidget):
    def __init__(self, app_state: AppState, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self._build_ui()
        self._refresh_ports()

        app_state.engine_ready.connect(self._sync_connect_button)
        app_state.engine_lost.connect(self._sync_connect_button)
        self._sync_connect_button()

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start(500)

    def _build_ui(self):
        scroll = QtWidgets.QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        content = QtWidgets.QWidget()
        scroll.setWidget(content)
        root = QtWidgets.QVBoxLayout(content)
        root.setContentsMargins(Spacing.lg, Spacing.lg, Spacing.lg, Spacing.lg)
        root.setSpacing(Spacing.md)

        columns = QtWidgets.QHBoxLayout()
        columns.setSpacing(Spacing.md)
        root.addLayout(columns)
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(Spacing.md)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(Spacing.md)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)

        # ── Connection ──────────────────────────────────────────
        conn = SectionCard("Audio source", actions=(ConnectionPill(self.app_state),))

        self.source_combo = QtWidgets.QComboBox()
        self.source_combo.setMinimumWidth(240)
        self.source_combo.addItem("ESP32 over USB", "serial")
        self.source_combo.addItem("Demo signal (no hardware)", "demo")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        conn.add(_setting_row("Source", "Use the demo to try every feature without the board.",
                              self.source_combo))

        port_box = QtWidgets.QWidget()
        port_layout = QtWidgets.QHBoxLayout(port_box)
        port_layout.setContentsMargins(0, 0, 0, 0)
        port_layout.setSpacing(Spacing.xs)
        self.port_combo = QtWidgets.QComboBox()
        self.port_combo.setMinimumWidth(240)
        port_layout.addWidget(self.port_combo)
        refresh = QtWidgets.QPushButton("Rescan")
        refresh.clicked.connect(self._refresh_ports)
        port_layout.addWidget(refresh)
        self.port_row = _setting_row("Serial port", "Auto picks the first CP210x / CH340 / Espressif device.",
                                     port_box)
        conn.add(self.port_row)

        self.baud_combo = QtWidgets.QComboBox()
        for b in BAUD_RATES:
            self.baud_combo.addItem(f"{b:,}", b)
        idx = self.baud_combo.findData(self.app_state.baud_rate)
        self.baud_combo.setCurrentIndex(max(0, idx))
        self.baud_row = _setting_row("Baud rate", "Must match Serial.begin() in the firmware (921600).",
                                     self.baud_combo)
        conn.add(self.baud_row)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch(1)
        self.connect_button = QtWidgets.QPushButton("Connect")
        self.connect_button.setProperty("variant", "primary")
        self.connect_button.setMinimumWidth(130)
        self.connect_button.clicked.connect(self._on_connect_clicked)
        btn_row.addWidget(self.connect_button)
        conn.content_layout().addLayout(btn_row)
        left.addWidget(conn)

        # ── Status ──────────────────────────────────────────────
        status = SectionCard("Connection details")
        self.info = _InfoGrid(["State", "Port", "Protocol", "Firmware", "Mic (raw I2S)", "Samples received",
                               "Bad frames", "Latency", "Last error"])
        status.add(self.info)
        self.tip = QtWidgets.QLabel("")
        self.tip.setWordWrap(True)
        self.tip.setProperty("variant", "secondary")
        status.add(self.tip)
        left.addWidget(status)
        left.addStretch(1)

        # ── Audio ───────────────────────────────────────────────
        audio = SectionCard("Audio")
        self.nr_toggle = ToggleSwitch(checked=self.app_state.noise_reduction_enabled)
        self.nr_toggle.toggled.connect(self.app_state.set_noise_reduction_enabled)
        self.app_state.noise_reduction_changed.connect(lambda v: self.nr_toggle.set_checked(v))
        audio.add(_setting_row("Noise reduction",
                               "Spectral subtraction. Learns the background noise during quiet moments.",
                               self.nr_toggle))
        self.ref_spin = QtWidgets.QDoubleSpinBox()
        self.ref_spin.setRange(415.0, 466.0)
        self.ref_spin.setDecimals(1)
        self.ref_spin.setSingleStep(0.5)
        self.ref_spin.setSuffix(" Hz")
        self.ref_spin.setValue(self.app_state.reference_pitch_hz)
        self.ref_spin.valueChanged.connect(self.app_state.set_reference_pitch)
        self.app_state.reference_pitch_changed.connect(self.ref_spin.setValue)
        audio.add(_setting_row("Reference pitch (A4)",
                               "Concert pitch used for note names and the tuner. Standard is 440 Hz.",
                               self.ref_spin))
        right.addWidget(audio)

        # ── Data ────────────────────────────────────────────────
        data = SectionCard("Data")
        self.log_toggle = ToggleSwitch(checked=self.app_state.logging_enabled)
        self.log_toggle.toggled.connect(self.app_state.set_logging_enabled)
        data.add(_setting_row("Session logging",
                              "Write note and sound-class changes to a CSV file in logs/.",
                              self.log_toggle))
        folders = QtWidgets.QHBoxLayout()
        for label, path in (("Open logs folder", LOGS_DIR), ("Open recordings folder", RECORDINGS_DIR)):
            b = QtWidgets.QPushButton(label)
            b.clicked.connect(lambda _c=False, p=path: QtGui.QDesktopServices.openUrl(
                QtCore.QUrl.fromLocalFile(p)))
            folders.addWidget(b)
        folders.addStretch(1)
        data.content_layout().addLayout(folders)
        right.addWidget(data)

        # ── Shortcuts ───────────────────────────────────────────
        keys = SectionCard("Keyboard shortcuts")
        shortcuts = _InfoGrid(["Ctrl+1 … 6", "Ctrl+R", "Space", "F11"])
        shortcuts.set("Ctrl+1 … 6", "Switch page")
        shortcuts.set("Ctrl+R", "Start / stop recording")
        shortcuts.set("Space", "Listen (Song ID page)")
        shortcuts.set("F11", "Toggle maximised window")
        keys.add(shortcuts)
        right.addWidget(keys)
        right.addStretch(1)

        is_demo = self.app_state.serial_port == DEMO_PORT
        self.source_combo.setCurrentIndex(1 if is_demo else 0)
        self._on_source_changed()

    # ── helpers
    def _refresh_ports(self):
        current = self.port_combo.currentData() or self.app_state.serial_port
        self.port_combo.clear()
        self.port_combo.addItem("Auto-detect", "auto")
        for device, desc, is_esp in list_serial_ports():
            label = f"{device}  —  {desc}" if desc and desc != "n/a" else device
            if is_esp:
                label += "  ★"
            self.port_combo.addItem(label, device)
        if current and current not in ("auto", DEMO_PORT) and self.port_combo.findData(current) < 0:
            self.port_combo.addItem(f"{current}  (not present)", current)
        idx = self.port_combo.findData(current)
        self.port_combo.setCurrentIndex(max(0, idx))

    def _on_source_changed(self, *_):
        serial = self.source_combo.currentData() == "serial"
        self.port_row.setEnabled(serial)
        self.baud_row.setEnabled(serial)

    def _sync_connect_button(self):
        running = self.app_state.engine is not None
        self.connect_button.setText("Disconnect" if running else "Connect")
        self.connect_button.setProperty("variant", "danger" if running else "primary")
        self.connect_button.style().unpolish(self.connect_button)
        self.connect_button.style().polish(self.connect_button)

    def _on_connect_clicked(self):
        if self.app_state.engine is not None:
            self.app_state.disconnect_engine()
            return
        if self.source_combo.currentData() == "demo":
            self.app_state.connect_engine(DEMO_PORT, 0)
        else:
            self.app_state.connect_engine(self.port_combo.currentData() or "auto",
                                          self.baud_combo.currentData())

    def _refresh_status(self):
        if not self.isVisible():
            return
        d = self.app_state.connection_details()
        self.info.set("State", d["state"])
        self.info.set("Port", d["port"])
        self.info.set("Protocol", {"binary": "binary frames (v2 firmware)",
                                   "text": "text lines (old firmware, slower)",
                                   "detect": "detecting…"}.get(d["protocol"], d["protocol"]))
        self.info.set("Firmware", self.app_state.firmware_info or "-")
        raw = self.app_state.mic_raw_peak
        if raw is None:
            self.info.set("Mic (raw I2S)", "-")
        else:
            self.info.set("Mic (raw I2S)", f"peak {raw:,}" + ("  \u2014 no signal from mic" if raw <= 1 else ""))
        self.info.set("Samples received", f"{d['samples']:,}")
        self.info.set("Bad frames", d["bad_frames"])
        lat = self.app_state.latency_ms()
        self.info.set("Latency", f"{lat:.1f} ms" if lat else "-")
        self.info.set("Last error", d["error"] or "-")
        self.tip.setText(self._tip_for(d))

    def _tip_for(self, d) -> str:
        if self.app_state.engine is None:
            return "Not connected. Plug in the ESP32 and press Connect, or pick the demo signal."
        if self.app_state.is_connected and (self.app_state.mic_raw_peak or 0) <= 1 and self.app_state.mic_raw_peak is not None:
            return ("The board is streaming but the microphone sends only zeros. Check the "
                    "INMP441 wiring: SD\u2192GPIO32, SCK\u2192GPIO14, WS\u2192GPIO15, "
                    "VDD\u21923V3 (not 5V), L/R\u2192GND, and that every jumper is seated.")
        if self.app_state.is_demo or self.app_state.is_connected:
            if d["protocol"] == "text":
                return ("Old firmware detected. Flash firmware/harmony_hub_firmware for "
                        "lower latency and OLED tuner support.")
            fw = self.app_state.firmware_info
            if fw and "fw=" in fw and f"fw={FIRMWARE_VERSION_EXPECTED}" not in fw:
                return f"Firmware differs from the expected {FIRMWARE_VERSION_EXPECTED}; consider re-flashing."
            return ""
        err = d["error"].lower()
        if "permission" in err:
            return ("Permission denied on the serial port. Run: sudo usermod -aG dialout $USER "
                    "then log out and back in.")
        if "busy" in err or "resource" in err:
            return "The port is in use. Close the Arduino Serial Monitor (or any other app using it)."
        if "no esp32" in err:
            return ("No board found. Check the USB cable carries data (not charge-only). "
                    "CH340 boards on Fedora: sudo dnf remove brltty")
        if d["state"].startswith("Port open"):
            return ("Port is open but no audio is arriving. Check the baud rate, press the board's "
                    "EN/RST button, and make sure the HarmonyHub firmware is flashed.")
        return ""
