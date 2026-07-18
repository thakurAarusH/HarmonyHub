"""
app/core/recorder.py
======================
WAV recording. Call start(), feed int16 chunks via write() (safe to
call unconditionally — it's a no-op when not recording), call stop()
to finalize and save. Files are numbered *and* timestamped so nothing
gets silently overwritten and sessions stay sortable.
"""

import os
import re
import time
from datetime import datetime

import numpy as np
import soundfile as sf

from app.config import RECORDINGS_DIR, SAMPLE_RATE


class Recorder:
    def __init__(self, recordings_dir: str = RECORDINGS_DIR, sample_rate: int = SAMPLE_RATE):
        self.recordings_dir = recordings_dir
        self.sample_rate = sample_rate
        os.makedirs(recordings_dir, exist_ok=True)
        self._recording = False
        self._buffer = []
        self._start_time = None
        self.last_saved_path = ""

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def elapsed_seconds(self) -> float:
        if not self._recording or self._start_time is None:
            return 0.0
        return time.time() - self._start_time

    def start(self):
        if self._recording:
            return
        self._buffer = []
        self._start_time = time.time()
        self._recording = True

    def write(self, chunk: np.ndarray):
        if self._recording:
            self._buffer.append(chunk.astype(np.int16).copy())

    def stop(self) -> str:
        """Finalizes and saves. Returns the saved file path, or ''
        if nothing was captured (e.g. stop() called immediately after
        start() with no audio in between)."""
        if not self._recording:
            return ""
        self._recording = False
        if not self._buffer:
            return ""
        audio = np.concatenate(self._buffer).astype(np.int16)
        path = self._next_path()
        sf.write(path, audio, self.sample_rate, subtype="PCM_16")
        self.last_saved_path = path
        self._buffer = []
        return path

    def _next_path(self) -> str:
        existing = [f for f in os.listdir(self.recordings_dir)
                    if re.match(r"recording_\d+.*\.wav$", f)]
        nums = [int(re.findall(r"\d+", f)[0]) for f in existing] if existing else [0]
        n = max(nums) + 1 if existing else 1
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.recordings_dir, f"recording_{n:03d}_{timestamp}.wav")
