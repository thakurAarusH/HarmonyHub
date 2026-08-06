import threading
import time

import numpy as np
import serial

from app.config import SERIAL_CHUNK_SAMPLES


class SerialLink(threading.Thread):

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

        self.last_data_time = 0.0     
        self.samples_received = 0     

    #outbound commands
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

    #lifecycle
    def stop(self):
        self._stop_flag.set()

    def is_data_flowing(self, timeout_s: float) -> bool:
        if self.last_data_time == 0.0:
            return False
        return (time.time() - self.last_data_time) < timeout_s

    def run(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1)
            time.sleep(1.5)   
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
                continue   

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
