"""
Qt wrapper around app/core/fingerprint.py: keeps a local library of reference
tracks on disk (one JSON file per track under recordings/_fingerprints/) and
runs matching and file imports on background threads.

identify_async() always ends in exactly one of match_found or no_match.
An empty library reports no_match; nothing is ever made up.
"""

import os
import json
import threading
import uuid

import numpy as np
from PyQt5 import QtCore
from PyQt5.QtCore import pyqtSignal

from app.core.fingerprint import fingerprint_audio, score_against_index
from app.core.audio_io import load_audio
from app.config import (
    FINGERPRINTS_DIR, SAMPLE_RATE, FINGERPRINT_MIN_SCORE, FINGERPRINT_FORMAT_VERSION,
)

# best offset-aligned score must beat the runner-up track by this factor
MATCH_MARGIN = 1.5
MAX_IMPORT_SECONDS = 600


class SongIdentifier(QtCore.QObject):
    searching_started = pyqtSignal()
    match_found = pyqtSignal(str, str, int)     # track_id, name, score
    no_match = pyqtSignal(int)                  # best score seen (0 if none)
    library_changed = pyqtSignal()
    track_added = pyqtSignal(str, str)          # track_id, name
    import_failed = pyqtSignal(str, str)        # name, error

    def __init__(self, library_dir: str = FINGERPRINTS_DIR, parent=None):
        super().__init__(parent)
        self.library_dir = library_dir
        os.makedirs(library_dir, exist_ok=True)

        self.tracks = {}     # track_id -> {name, image_path, duration_s, source}
        self._index = {}     # hash_key -> [(track_id, anchor_frame), ...]
        self.skipped_old_format = 0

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
        tracks, index = {}, {}
        self.skipped_old_format = 0
        if os.path.isdir(self.library_dir):
            for fname in sorted(os.listdir(self.library_dir)):
                if not fname.endswith(".json"):
                    continue
                path = os.path.join(self.library_dir, fname)
                try:
                    with open(path, "r") as f:
                        data = json.load(f)
                except (json.JSONDecodeError, OSError):
                    continue   # skip a corrupt file rather than fail the whole library
                if data.get("version") != FINGERPRINT_FORMAT_VERSION:
                    self.skipped_old_format += 1
                    continue
                self._register(data, tracks, index)
        with self._lock:
            self.tracks, self._index = tracks, index

    @staticmethod
    def _register(data: dict, tracks: dict, index: dict):
        track_id = data["track_id"]
        tracks[track_id] = {
            "name": data["name"],
            "image_path": data.get("image_path"),
            "duration_s": data.get("duration_s", 0.0),
            "source": data.get("source", "live"),
        }
        for key_list, anchor in data["hashes"]:
            index.setdefault(tuple(key_list), []).append((track_id, anchor))

    def _save_track(self, samples: np.ndarray, name: str, image_path: str, source: str,
                    sample_rate: int) -> str:
        fp = fingerprint_audio(samples, sample_rate)
        track_id = uuid.uuid4().hex[:12]
        record = {
            "version": FINGERPRINT_FORMAT_VERSION,
            "track_id": track_id,
            "name": name,
            "image_path": image_path,
            "duration_s": fp.duration_s,
            "source": source,
            "hashes": [[list(key), t] for key, t in fp.hashes],
        }
        path = os.path.join(self.library_dir, f"{track_id}.json")
        with open(path, "w") as f:
            json.dump(record, f)
        # one lock for copy, add and swap, or songs saved together overwrite each other
        with self._lock:
            tracks, index = dict(self.tracks), {k: list(v) for k, v in self._index.items()}
            self._register(record, tracks, index)
            self.tracks, self._index = tracks, index
        return track_id

    def add_track(self, samples: np.ndarray, name: str, image_path: str = None,
                  sample_rate: int = SAMPLE_RATE, source: str = "live") -> str:
        track_id = self._save_track(samples, name, image_path, source, sample_rate)
        self.track_added.emit(track_id, name)
        self.library_changed.emit()
        return track_id

    def import_file_async(self, path: str, name: str = None):
        """Decode, resample and fingerprint an audio file on a worker thread."""
        name = name or os.path.splitext(os.path.basename(path))[0]

        def work():
            try:
                samples = load_audio(path, SAMPLE_RATE, max_seconds=MAX_IMPORT_SECONDS)
                if len(samples) < SAMPLE_RATE:
                    raise ValueError("file is shorter than one second")
                track_id = self._save_track(samples, name, None, "file", SAMPLE_RATE)
            except Exception as e:      # surfaced to the user, never fatal
                self.import_failed.emit(name, str(e))
                return
            self.track_added.emit(track_id, name)
            self.library_changed.emit()

        threading.Thread(target=work, daemon=True).start()

    def rename_track(self, track_id: str, new_name: str):
        path = os.path.join(self.library_dir, f"{track_id}.json")
        if track_id not in self.tracks or not os.path.exists(path):
            return
        with open(path, "r") as f:
            data = json.load(f)
        data["name"] = new_name
        with open(path, "w") as f:
            json.dump(data, f)
        self.tracks[track_id]["name"] = new_name
        self.library_changed.emit()

    def remove_track(self, track_id: str):
        if track_id not in self.tracks:
            return
        path = os.path.join(self.library_dir, f"{track_id}.json")
        if os.path.exists(path):
            os.remove(path)
        # rebuilding is simpler than surgically removing index entries
        self._load_library()
        self.library_changed.emit()

    # ── matching (background thread) ────────────────────────────
    def identify_async(self, samples: np.ndarray, sample_rate: int = SAMPLE_RATE):
        with self._lock:
            if self._busy:
                return
            self._busy = True

        self.searching_started.emit()
        thread = threading.Thread(
            target=self._run_match, args=(samples.copy(), sample_rate), daemon=True)
        thread.start()

    def _run_match(self, samples: np.ndarray, sample_rate: int):
        track_id, score, runner_up = None, 0, 0
        with self._lock:
            tracks, index = self.tracks, self._index
        if tracks:
            fp = fingerprint_audio(samples, sample_rate)
            ranked = [(t, sc) for t, sc in score_against_index(fp.hashes, index) if t in tracks]
            if ranked:
                track_id, score = ranked[0]
                # the same song added twice shouldn't count as a competing match
                name = tracks[track_id]["name"].strip().lower()
                others = [sc for t, sc in ranked[1:] if tracks[t]["name"].strip().lower() != name]
                runner_up = others[0] if others else 0

        with self._lock:
            self._busy = False

        confident = score >= FINGERPRINT_MIN_SCORE and score >= runner_up * MATCH_MARGIN
        if track_id and confident and track_id in tracks:
            self.match_found.emit(track_id, tracks[track_id]["name"], score)
        else:
            self.no_match.emit(score)
