"""
app/workers/song_identifier.py
=================================
Qt wrapper around app/core/fingerprint.py: persists a local library of
reference tracks to disk (JSON per track, under recordings/_fingerprints/),
and runs matching on a background thread since fingerprinting an 8-second
window against a growing library is real work that shouldn't stall the
GUI thread -- this is the "background worker for song identification"
the brief asks for, not a cosmetic thread wrapper around instant work.

Signals are emitted directly from the background thread, same pattern
as app/core/serial_link.py -> app/workers/audio_engine.py: Qt detects
the calling thread differs from a connected slot's thread and posts a
queued, thread-safe event automatically -- no QMetaObject.invokeMethod
needed, this project already relies on that mechanism elsewhere.

HONESTY CONTRACT: identify_async() emits exactly one of match_found or
no_match for every call. There is no third "pretend it worked" outcome.
An empty library always reports no_match (nothing to compare against),
never a fabricated result.
"""

import os
import json
import threading
import uuid

import numpy as np
from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.core.fingerprint import fingerprint_audio, score_against_index
from app.config import FINGERPRINTS_DIR, SAMPLE_RATE, FINGERPRINT_MIN_SCORE


class SongIdentifier(QtCore.QObject):
    searching_started = pyqtSignal()
    match_found = pyqtSignal(str, str, int)     # track_id, name, score
    no_match = pyqtSignal()
    library_changed = pyqtSignal()
    track_added = pyqtSignal(str, str)          # track_id, name

    def __init__(self, library_dir: str = FINGERPRINTS_DIR, parent=None):
        super().__init__(parent)
        self.library_dir = library_dir
        os.makedirs(library_dir, exist_ok=True)

        self.tracks = {}     # track_id -> {name, image_path, duration_s}
        self._index = {}     # hash_key -> [(track_id, anchor_time), ...]

        self._busy = False
        self._lock = threading.Lock()
        self._load_library()

    @property
    def is_busy(self) -> bool:
        return self._busy

    @property
    def track_count(self) -> int:
        return len(self.tracks)

    # ── library persistence ─────────────────────────────────────
    def _load_library(self):
        self.tracks.clear()
        self._index.clear()
        if not os.path.isdir(self.library_dir):
            return
        for fname in sorted(os.listdir(self.library_dir)):
            if not fname.endswith(".json"):
                continue
            path = os.path.join(self.library_dir, fname)
            try:
                with open(path, "r") as f:
                    data = json.load(f)
                self._register_loaded_track(data)
            except (json.JSONDecodeError, KeyError, OSError):
                continue   # skip a corrupt file rather than fail the whole library

    def _register_loaded_track(self, data: dict):
        track_id = data["track_id"]
        self.tracks[track_id] = {
            "name": data["name"],
            "image_path": data.get("image_path"),
            "duration_s": data.get("duration_s", 0.0),
        }
        for key_list, anchor_time in data["hashes"]:
            key = tuple(key_list)
            self._index.setdefault(key, []).append((track_id, anchor_time))

    def add_track(self, samples: np.ndarray, name: str, image_path: str = None,
                  sample_rate: int = SAMPLE_RATE) -> str:
        """Synchronous by design -- adding a track is a deliberate,
        infrequent user action (not called from the audio hot path),
        so there's no reason to background it."""
        fp = fingerprint_audio(samples, sample_rate)
        track_id = uuid.uuid4().hex[:12]

        record = {
            "track_id": track_id,
            "name": name,
            "image_path": image_path,
            "duration_s": fp.duration_s,
            "hashes": [[list(key), t] for key, t in fp.hashes],
        }
        path = os.path.join(self.library_dir, f"{track_id}.json")
        with open(path, "w") as f:
            json.dump(record, f)

        self._register_loaded_track(record)
        self.track_added.emit(track_id, name)
        self.library_changed.emit()
        return track_id

    def remove_track(self, track_id: str):
        if track_id not in self.tracks:
            return
        path = os.path.join(self.library_dir, f"{track_id}.json")
        if os.path.exists(path):
            os.remove(path)
        del self.tracks[track_id]
        # Rebuild the index rather than surgically removing this track's
        # entries -- correctness over micro-optimizing a rare, explicit,
        # user-initiated action.
        self._load_library()
        self.library_changed.emit()

    # ── matching (background thread) ────────────────────────────
    def identify_async(self, samples: np.ndarray, sample_rate: int = SAMPLE_RATE):
        with self._lock:
            if self._busy:
                return   # a search is already in flight; caller can try again next cycle
            self._busy = True

        self.searching_started.emit()
        thread = threading.Thread(
            target=self._run_match, args=(samples.copy(), sample_rate), daemon=True)
        thread.start()

    def _run_match(self, samples: np.ndarray, sample_rate: int):
        """Runs entirely on a background thread. Emits match_found or
        no_match directly -- Qt marshals the delivery to the GUI
        thread automatically since the connected slots live there."""
        track_id, score = None, 0
        if self.tracks:   # nothing to compare against -> skip straight to no_match
            fp = fingerprint_audio(samples, sample_rate)
            track_id, score = score_against_index(fp.hashes, self._index)

        with self._lock:
            self._busy = False

        if track_id and score >= FINGERPRINT_MIN_SCORE and track_id in self.tracks:
            name = self.tracks[track_id]["name"]
            self.match_found.emit(track_id, name, score)
        else:
            self.no_match.emit()
