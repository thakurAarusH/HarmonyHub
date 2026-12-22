"""
Serial transport between the ESP32 and the app.

ESP32 -> PC: binary frames (see app/config.py for the layout). Older firmware
that prints one decimal sample per line is still understood; the parser
switches to that mode automatically if it never sees a frame header.

PC -> ESP32: short ASCII command lines (NOTE:A4, CENTS:-12, MODE:TUNER, ...).

The read loop runs on its own thread, reconnects by itself when the board is
unplugged and replugged, and delivers fixed-size int16 chunks through a plain
callback. No Qt in here.
"""

import re
import threading
import time

import numpy as np
import serial
from serial.tools import list_ports

from app.config import (
    SERIAL_CHUNK_SAMPLES, FRAME_MAGIC, FRAME_TYPE_AUDIO, FRAME_TYPE_INFO,
    ESP32_USB_VIDS, RECONNECT_INTERVAL_S,
)

_HEADER_LEN = 5          # magic(2) + type(1) + length(2)
_MAX_PAYLOAD = 4096
_TEXT_DETECT_BYTES = 4096
_TEXT_LINE = re.compile(rb"(?m)^-?\d{1,6}\r?$")


def list_serial_ports():
    """[(device, description, looks_like_esp32)] sorted with ESP32 candidates first."""
    ports = []
    for p in list_ports.comports():
        is_esp = p.vid in ESP32_USB_VIDS
        desc = p.description or ""
        if is_esp and ESP32_USB_VIDS[p.vid] not in desc:
            desc = f"{desc} ({ESP32_USB_VIDS[p.vid]})".strip()
        ports.append((p.device, desc, is_esp))
    ports.sort(key=lambda t: (not t[2], t[0]))
    return ports


def find_esp32_port():
    """Best guess at the ESP32's port, or None."""
    ports = list_serial_ports()
    for device, _desc, is_esp in ports:
        if is_esp:
            return device
    for device, _desc, _ in ports:
        if "USB" in device or "ACM" in device:
            return device
    return None


class FrameParser:
    """Turns a raw byte stream into ('audio', ndarray) / ('info', str) events.

    Pure and stateful, so it can be fed arbitrary slices of the stream."""

    def __init__(self):
        self._buf = bytearray()
        self.mode = "detect"        # 'detect' -> 'binary' | 'text'
        self.bad_frames = 0
        self._seen = 0

    def feed(self, data: bytes):
        self._buf += data
        self._seen += len(data)
        events = []

        # The board resets when the port opens and prints its ROM boot log at
        # 115200 baud, which reads as kilobytes of junk at 921600. So "text"
        # is only chosen on real evidence (many integer-only lines), and a
        # frame header always wins, even after text mode was picked.
        if self.mode != "binary" and FRAME_MAGIC in self._buf:
            self.mode = "binary"
        elif self.mode == "detect":
            if len(_TEXT_LINE.findall(bytes(self._buf[-_TEXT_DETECT_BYTES:]))) >= 32:
                self.mode = "text"
            else:
                if len(self._buf) > 4 * _TEXT_DETECT_BYTES:
                    del self._buf[:-_TEXT_DETECT_BYTES]
                return events

        if self.mode == "binary":
            self._parse_binary(events)
        else:
            self._parse_text(events)
        return events

    def _parse_binary(self, events):
        buf = self._buf
        while True:
            start = buf.find(FRAME_MAGIC)
            if start < 0:
                # keep a trailing 0xA5 in case the magic is split across reads
                del buf[:max(0, len(buf) - 1)]
                return
            if start:
                del buf[:start]
            if len(buf) < _HEADER_LEN:
                return
            ftype = buf[2]
            length = buf[3] | (buf[4] << 8)
            if length > _MAX_PAYLOAD:
                self.bad_frames += 1
                del buf[:2]
                continue
            total = _HEADER_LEN + length + 1
            if len(buf) < total:
                return
            payload = bytes(buf[_HEADER_LEN:_HEADER_LEN + length])
            checksum = buf[_HEADER_LEN + length]
            if (sum(payload) & 0xFF) != checksum:
                self.bad_frames += 1
                del buf[:2]
                continue
            del buf[:total]

            if ftype == FRAME_TYPE_AUDIO and length % 2 == 0:
                events.append(("audio", np.frombuffer(payload, dtype="<i2").astype(np.int16)))
            elif ftype == FRAME_TYPE_INFO:
                events.append(("info", payload.decode("ascii", errors="ignore").strip()))

    def _parse_text(self, events):
        buf = self._buf
        nl = buf.rfind(b"\n")
        if nl < 0:
            if len(buf) > 65536:
                buf.clear()
            return
        block = bytes(buf[:nl])
        del buf[:nl + 1]
        values = []
        for line in block.split(b"\n"):
            line = line.strip()
            if not line:
                continue
            try:
                values.append(int(line))
            except ValueError:
                text = line.decode("ascii", errors="ignore")
                if text:
                    events.append(("info", text))
        if values:
            arr = np.clip(np.array(values, dtype=np.int32), -32768, 32767).astype(np.int16)
            events.append(("audio", arr))


class SerialLink(threading.Thread):

    def __init__(self, port: str, baud: int, on_samples, on_connection_changed,
                 on_info=None):
        super().__init__(daemon=True)
        self.requested_port = port
        self.port = port
        self.baud = baud
        self.on_samples = on_samples
        self.on_connection_changed = on_connection_changed
        self.on_info = on_info

        self._stop_flag = threading.Event()
        self.ser = None
        self.connected = False
        self.last_error = ""
        self.protocol = "-"
        self.firmware_info = ""
        self.bad_frames = 0
        self._write_lock = threading.Lock()
        self._last_sent = {}

        self.last_data_time = 0.0
        self.samples_received = 0

    #outbound commands
    def send_command(self, cmd: str):
        ser = self.ser
        if ser is not None and ser.is_open:
            try:
                with self._write_lock:
                    ser.write((cmd + "\n").encode("ascii", errors="ignore"))
            except (serial.SerialException, OSError):
                pass

    def _send_if_changed(self, key: str, cmd: str):
        if self._last_sent.get(key) != cmd:
            self._last_sent[key] = cmd
            self.send_command(cmd)

    def send_note(self, note: str):
        self._send_if_changed("note", f"NOTE:{note}")

    def send_cents(self, cents: int):
        self._send_if_changed("cents", f"CENTS:{int(cents)}")

    def send_vu(self, level: int):
        self._send_if_changed("vu", f"VU:{int(level)}")

    def send_status(self, connected: bool):
        self._send_if_changed("status", f"STATUS:{'CONNECTED' if connected else 'NOT_CONNECTED'}")

    def send_recording(self, recording: bool):
        self._send_if_changed("rec", f"REC:{'ON' if recording else 'OFF'}")

    def send_class(self, label: str):
        self._send_if_changed("class", f"CLASS:{label}")

    def send_mode(self, mode: str):
        """mode: 'LIVE' | 'TUNER' | 'SONGID'."""
        self._send_if_changed("mode", f"MODE:{mode}")

    def send_song_status(self, status: str, title: str = ""):
        """status: 'SEARCHING' | 'MATCH' | 'NOMATCH' | 'IDLE'."""
        if status == "MATCH" and title:
            self._send_if_changed("song", f"SONGID:MATCH:{title[:40]}")
        else:
            self._send_if_changed("song", f"SONGID:{status}")

    #lifecycle
    def stop(self):
        self._stop_flag.set()

    def is_data_flowing(self, timeout_s: float) -> bool:
        if self.last_data_time == 0.0:
            return False
        return (time.time() - self.last_data_time) < timeout_s

    def _resolve_port(self):
        if self.requested_port and self.requested_port != "auto":
            return self.requested_port
        return find_esp32_port()

    def _open(self) -> bool:
        port = self._resolve_port()
        if port is None:
            self.last_error = "No ESP32 found. Plug it in over USB."
            return False
        try:
            ser = serial.Serial(port, self.baud, timeout=0.05)
        except (serial.SerialException, OSError) as e:
            self.last_error = str(e)
            return False
        self.port = port
        self.ser = ser
        self.last_error = ""
        return True

    def run(self):
        while not self._stop_flag.is_set():
            if not self._open():
                self._stop_flag.wait(RECONNECT_INTERVAL_S)
                continue
            self._read_loop()
            self._close()
            if not self._stop_flag.is_set():
                self._stop_flag.wait(RECONNECT_INTERVAL_S)

    def _close(self):
        if self.connected:
            self.connected = False
            self.on_connection_changed(False)
        ser, self.ser = self.ser, None
        if ser is not None:
            try:
                if ser.is_open:
                    with self._write_lock:
                        ser.write(b"STATUS:NOT_CONNECTED\n")
                ser.close()
            except (serial.SerialException, OSError):
                pass

    def _read_loop(self):
        parser = FrameParser()
        acc = np.empty(0, dtype=np.int16)
        self._last_sent.clear()
        ser = self.ser
        try:
            ser.reset_input_buffer()
        except (serial.SerialException, OSError):
            pass
        hello_sent_at = 0.0
        hello_tries = 0
        self.firmware_info = ""

        while not self._stop_flag.is_set():
            try:
                data = ser.read(max(1, ser.in_waiting))
            except (serial.SerialException, OSError, TypeError) as e:
                self.last_error = f"Lost connection: {e}"
                return

            now = time.time()
            if not self.firmware_info and hello_tries < 6 and now - hello_sent_at > 1.0:
                # most ESP32 boards reset when the port opens; keep asking until it answers
                hello_sent_at = now
                hello_tries += 1
                self.send_command("HELLO?")

            if not data:
                continue

            for kind, value in parser.feed(data):
                if kind == "info":
                    if value.startswith("HELLO"):
                        self.firmware_info = value
                    if self.on_info is not None:
                        self.on_info(value)
                    continue
                if len(acc):
                    acc = np.concatenate([acc, value])
                else:
                    acc = value
                if not self.connected:
                    self.connected = True
                    self.on_connection_changed(True)
                    self.send_status(True)
                while len(acc) >= SERIAL_CHUNK_SAMPLES:
                    chunk, acc = acc[:SERIAL_CHUNK_SAMPLES], acc[SERIAL_CHUNK_SAMPLES:]
                    self.last_data_time = time.time()
                    self.samples_received += len(chunk)
                    self.on_samples(chunk)

            self.protocol = parser.mode
            self.bad_frames = parser.bad_frames
