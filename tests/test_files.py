import csv

import numpy as np
import soundfile as sf

from app.config import SAMPLE_RATE
from app.core.audio_io import list_recordings, load_audio
from app.core.recorder import Recorder
from app.core.session_logger import SessionLogger


def test_recording_is_saved_exactly(tmp_path, tone):
    rec = Recorder(recordings_dir=str(tmp_path))
    a, b = tone(440.0, 0.1), tone(220.0, 0.1)
    rec.write(a)                       # ignored: not recording yet
    rec.start()
    rec.write(a)
    rec.write(b)
    path = rec.stop()
    data, sr = sf.read(path, dtype="int16")
    assert sr == SAMPLE_RATE
    assert np.array_equal(data, np.concatenate([a, b]))
    assert not rec.is_recording


def test_empty_recording_saves_nothing(tmp_path):
    rec = Recorder(recordings_dir=str(tmp_path))
    assert rec.stop() == ""
    rec.start()
    assert rec.stop() == ""
    assert list(tmp_path.iterdir()) == []


def test_recording_numbers_continue_from_the_highest(tmp_path, tone):
    (tmp_path / "recording_007_20260101_000000.wav").write_bytes(b"")
    rec = Recorder(recordings_dir=str(tmp_path))
    rec.start()
    rec.write(tone(440.0, 0.05))
    assert "recording_008_" in rec.stop()


def test_load_audio_converts_to_mono_at_the_app_rate(tmp_path):
    t = np.arange(44100) / 44100
    left = 0.5 * np.sin(2 * np.pi * 440 * t)
    path = tmp_path / "stereo.wav"
    sf.write(str(path), np.column_stack([left, left]), 44100)
    out = load_audio(str(path))
    assert out.dtype == np.int16
    assert len(out) == SAMPLE_RATE
    peak_bin = int(np.argmax(np.abs(np.fft.rfft(out))))
    assert peak_bin == 440             # one second of audio, so bins are 1 Hz
    assert len(load_audio(str(path), max_seconds=0.5)) == SAMPLE_RATE // 2


def test_list_recordings_handles_broken_and_missing_files(tmp_path, tone):
    sf.write(str(tmp_path / "ok.wav"), tone(440.0, 0.5), SAMPLE_RATE)
    (tmp_path / "broken.wav").write_bytes(b"not audio")
    (tmp_path / "notes.txt").write_text("skip me")
    items = {r["name"]: r["duration_s"] for r in list_recordings(str(tmp_path))}
    assert items == {"ok.wav": 0.5, "broken.wav": 0.0}
    assert list_recordings(str(tmp_path / "nope")) == []


def test_session_log_only_writes_changes(tmp_path):
    log = SessionLogger(logs_dir=str(tmp_path))
    log.log(note="--")
    log.enabled = False
    log.log(note="C4")
    assert list(tmp_path.iterdir()) == []

    log.enabled = True
    for note in ("A4", "A4", "B4"):
        log.log(note=note, note_conf=0.9)
    log.log(sound="Music", sound_conf=0.6)
    log.close()
    with open(log.path, newline="") as f:
        rows = list(csv.reader(f))
    assert [r[1:] for r in rows] == [
        ["event", "value", "confidence"],
        ["note", "A4", "0.90"], ["note", "B4", "0.90"], ["sound", "Music", "0.60"],
    ]
