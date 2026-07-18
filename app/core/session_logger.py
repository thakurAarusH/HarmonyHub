"""
app/core/session_logger.py
=============================
CSV session logger. Writes one row per note/sound-class *change*, not
per frame, so a real session produces a readable timeline instead of
thousands of duplicate rows.
"""

import os
import csv
from datetime import datetime

from app.config import LOGS_DIR


class SessionLogger:
    def __init__(self, logs_dir: str = LOGS_DIR):
        os.makedirs(logs_dir, exist_ok=True)
        fname = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.path = os.path.join(logs_dir, fname)
        self._f = open(self.path, "w", newline="")
        self._w = csv.writer(self._f)
        self._w.writerow(["timestamp", "event", "value", "confidence"])
        self._f.flush()
        self._last_note = ""
        self._last_sound = ""

    def log(self, note: str = None, note_conf: float = 0.0,
             sound: str = None, sound_conf: float = 0.0):
        ts = datetime.now().strftime("%H:%M:%S")
        if note and note != self._last_note:
            self._w.writerow([ts, "note", note, f"{note_conf:.2f}"])
            self._last_note = note
            self._f.flush()
        if sound and sound not in ("-", "") and sound != self._last_sound:
            self._w.writerow([ts, "sound", sound, f"{sound_conf:.2f}"])
            self._last_sound = sound
            self._f.flush()

    def close(self):
        if not self._f.closed:
            self._f.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
