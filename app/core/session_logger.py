import os
import csv
from datetime import datetime

from app.config import LOGS_DIR


class SessionLogger:
    """CSV log of note / sound-class changes. The file is only created once
    the first event is logged, so sessions where logging is off (or nothing
    happened) leave no empty files behind."""

    def __init__(self, logs_dir: str = LOGS_DIR):
        self.logs_dir = logs_dir
        self.enabled = True
        self.path = ""
        self._f = None
        self._w = None
        self._last_note = ""
        self._last_sound = ""

    def _ensure_open(self):
        if self._f is not None:
            return
        os.makedirs(self.logs_dir, exist_ok=True)
        fname = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.path = os.path.join(self.logs_dir, fname)
        self._f = open(self.path, "w", newline="")
        self._w = csv.writer(self._f)
        self._w.writerow(["timestamp", "event", "value", "confidence"])

    def log(self, note: str = None, note_conf: float = 0.0,
            sound: str = None, sound_conf: float = 0.0):
        if not self.enabled:
            return
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        wrote = False
        if note and note != "--" and note != self._last_note:
            self._ensure_open()
            self._w.writerow([ts, "note", note, f"{note_conf:.2f}"])
            wrote = True
        if note:
            self._last_note = note
        if sound and sound not in ("-", "") and sound != self._last_sound:
            self._ensure_open()
            self._w.writerow([ts, "sound", sound, f"{sound_conf:.2f}"])
            self._last_sound = sound
            wrote = True
        if wrote:
            self._f.flush()

    def close(self):
        if self._f is not None and not self._f.closed:
            self._f.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
