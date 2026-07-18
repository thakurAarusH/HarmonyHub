"""
app/core/serial_link.py
==========================
Bidirectional serial link to the ESP32. Pure Python — no Qt import
anywhere in this file — so the engine is usable and testable
independent of the UI framework. Runs its own read thread; delivers
audio chunks via a plain callback (app/workers/audio_engine.py wraps
that callback in a Qt signal for the UI side).

PROTOCOL
--------
ESP32 -> Python: one signed integer per line ("-1234\\n"), one audio
sample each — matches firmware/harmony_hub_firmware.ino's
`Serial.println(sample)` exactly.

Python -> ESP32:
    NOTE:A4                 current detected note
    STATUS:CONNECTED        dashboard is running
    STATUS:NOT_CONNECTED    dashboard closed / lost connection
    REC:ON / REC:OFF        recording state
    CLASS:Speech            current sound class
    MODE:LIVE / MODE:TUNER / MODE:SONGID    which OLED layout to show
    SONGID:SEARCHING                        fingerprinting in progress
    SONGID:MATCH:<title>                    match found, scrolling title
    SONGID:NOMATCH                          no match in the local library

The first four command types match the currently-flashed firmware
exactly. MODE: and SONGID: are new — safe to send today (the firmware's
parser silently ignores prefixes it doesn't recognize) but won't
change the OLED layout until the firmware gets a small, separate
update to act on them. That's an explicit future step, not bundled
silently into this file, so "keep everything that already works"
stays true on the hardware side.
"""

import threading
import time

import numpy as np
import serial

from app.config import SERIAL_CHUNK_SAMPLES


class SerialLink(threading.Thread):
    """One background thread: opens the port, reads samples, writes
    commands. All UI-facing state changes go through the on_samples /
    on_connection_changed callbacks."""

    def __init__(self, port: str, baud: int, on_samples, on_connection_changed):
        super().__init__(daemon=True)
        self.port = port
        self.baud = baud
        self.on_samples = on_samples
        self.on_connection_changed = on_connection_changed

        self._stop_flag = threading.Event()
        self.ser = None
        self.connected = False
        self.last_error = ""
        self._write_lock = threading.Lock()
        self._last_note_sent = ""
        self._last_status_sent = ""
        self._last_mode_sent = ""

        self.last_data_time = 0.0     # updated on every accepted chunk
        self.samples_received = 0     # running total, for diagnostics/Settings page

    # ── outbound commands ───────────────────────────────────────
    def send_command(self, cmd: str):
        if self.ser is not None and self.ser.is_open:
            try:
                with self._write_lock:
                    self.ser.write((cmd + "\n").encode("ascii"))
            except serial.SerialException:
                pass

    def send_note(self, note: str):
        if note != self._last_note_sent:
            self._last_note_sent = note
            self.send_command(f"NOTE:{note}")

    def send_status(self, connected: bool):
        s = "CONNECTED" if connected else "NOT_CONNECTED"
        if s != self._last_status_sent:
            self._last_status_sent = s
            self.send_command(f"STATUS:{s}")

    def send_recording(self, recording: bool):
        self.send_command(f"REC:{'ON' if recording else 'OFF'}")

    def send_class(self, label: str):
        self.send_command(f"CLASS:{label}")

    def send_mode(self, mode: str):
        """mode: 'LIVE' | 'TUNER' | 'SONGID'. See module docstring re:
        firmware support."""
        if mode != self._last_mode_sent:
            self._last_mode_sent = mode
            self.send_command(f"MODE:{mode}")

    def send_song_status(self, status: str, title: str = ""):
        """status: 'SEARCHING' | 'MATCH' | 'NOMATCH'."""
        if status == "MATCH" and title:
            self.send_command(f"SONGID:MATCH:{title}")
        else:
            self.send_command(f"SONGID:{status}")

    # ── lifecycle ────────────────────────────────────────────────
    def stop(self):
        self._stop_flag.set()

    def is_data_flowing(self, timeout_s: float) -> bool:
        """True if a sample chunk arrived within the last `timeout_s`
        seconds. Lets the caller detect a silently-dead link (cable
        unplugged but the OS hasn't closed the port yet) rather than
        trusting a one-time 'connected' flag forever."""
        if self.last_data_time == 0.0:
            return False
        return (time.time() - self.last_data_time) < timeout_s

    def run(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1)
            time.sleep(1.5)   # let the ESP32 finish its boot/reset after DTR toggle
            self.connected = True
            self.on_connection_changed(True)
            self.send_status(True)
        except serial.SerialException as e:
            self.connected = False
            self.last_error = str(e)
            self.on_connection_changed(False)
            return

        acc = []
        while not self._stop_flag.is_set():
            try:
                raw = self.ser.readline()
            except serial.SerialException as e:
                self.last_error = str(e)
                break
            if not raw:
                continue
            line = raw.decode("ascii", errors="ignore").strip()
            if not line:
                continue
            try:
                val = int(line)
            except ValueError:
                continue   # skip boot messages / garbage lines

            clamped = max(-32768, min(32767, val))
            acc.append(clamped)

            if len(acc) >= SERIAL_CHUNK_SAMPLES:
                chunk = np.array(acc, dtype=np.int16)
                acc.clear()
                self.last_data_time = time.time()
                self.samples_received += len(chunk)
                self.on_samples(chunk)

        if self.connected:
            self.connected = False
            self.on_connection_changed(False)
        if self.ser is not None and self.ser.is_open:
            self.ser.close()
