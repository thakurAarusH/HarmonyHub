import json
import threading

import numpy as np
import pytest

pytest.importorskip("PyQt5")
from PyQt5 import QtCore

from app.config import SAMPLE_RATE
from app.core.fingerprint import fingerprint_audio, generate_hashes, score_against_index
from app.workers.song_identifier import SongIdentifier


def melody(seed, seconds=12):
    """A repeatable run of random notes, different for each seed."""
    rng = np.random.default_rng(seed)
    t = np.arange(SAMPLE_RATE // 4) / SAMPLE_RATE
    env = np.exp(-t * 6)
    notes = [env * sum(np.sin(2 * np.pi * f * h * t) / h for h in (1, 2, 3))
             for f in rng.uniform(150, 1100, seconds * 4)]
    return (np.concatenate(notes) * 6000).astype(np.int16)


@pytest.fixture
def library(tmp_path):
    ident = SongIdentifier(library_dir=str(tmp_path))
    ident.results = []
    ident.match_found.connect(lambda _id, name, _s: ident.results.append(name),
                              QtCore.Qt.DirectConnection)
    ident.no_match.connect(lambda _s: ident.results.append(None), QtCore.Qt.DirectConnection)
    return ident


def test_hashes_respect_the_time_window():
    hashes = generate_hashes([(0, 10), (0, 20), (5, 30), (100, 40)])
    assert hashes == [((10, 30, 5), 0), ((20, 30, 5), 0)]


def test_score_counts_only_hashes_that_agree_on_an_offset():
    index = {"a": [("x", 10)], "b": [("x", 11)], "c": [("x", 50)]}
    assert score_against_index([("a", 0), ("b", 1), ("c", 2)], index) == [("x", 2)]


def test_too_short_clip_has_no_fingerprint():
    assert fingerprint_audio(np.zeros(100), SAMPLE_RATE).hashes == []


def test_finds_the_right_song_from_a_noisy_excerpt(library):
    songs = {f"song {s}": melody(s) for s in range(3)}
    for name, samples in songs.items():
        library.add_track(samples, name)
    noise = np.random.default_rng(9).normal(0, 200, SAMPLE_RATE * 6)
    for name, samples in songs.items():
        excerpt = samples[SAMPLE_RATE * 3:SAMPLE_RATE * 9] + noise
        library._run_match(excerpt, SAMPLE_RATE)
        assert library.results[-1] == name


def test_unknown_song_and_empty_library_report_no_match(library):
    library._run_match(melody(1), SAMPLE_RATE)
    library.add_track(melody(1), "known")
    library._run_match(melody(2), SAMPLE_RATE)
    assert library.results == [None, None]


def test_library_survives_a_restart_rename_and_remove(library, tmp_path):
    keep = library.add_track(melody(1), "first")
    drop = library.add_track(melody(2), "second")
    library.rename_track(keep, "renamed")
    library.remove_track(drop)
    again = SongIdentifier(library_dir=str(tmp_path))
    assert {k: v["name"] for k, v in again.tracks.items()} == {keep: "renamed"}


def test_songs_saved_at_the_same_time_are_all_kept(library, monkeypatch):
    # importing several files saves each one on its own thread
    register, barrier = library._register, threading.Barrier(2, timeout=0.5)

    def register_together(*args):
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            pass   # the other thread is being held back, which is fine
        register(*args)

    monkeypatch.setattr(library, "_register", register_together)
    threads = [threading.Thread(target=library.add_track, args=(melody(s), f"song {s}"))
               for s in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(v["name"] for v in library.tracks.values()) == ["song 1", "song 2"]


def test_corrupt_and_old_files_are_skipped(tmp_path):
    (tmp_path / "bad.json").write_text("{nope")
    (tmp_path / "old.json").write_text(json.dumps({"version": 1}))
    ident = SongIdentifier(library_dir=str(tmp_path))
    assert ident.track_count == 0
    assert ident.skipped_old_format == 1
