import numpy as np
import pytest

from app.config import PITCH_FRAME_SIZE, SAMPLE_RATE
from app.core.notes import cents_between
from app.core.pitch import PitchDetector


@pytest.mark.parametrize("freq, note", [
    (82.41, "E2"), (110.0, "A2"), (196.0, "G3"), (329.63, "E4"), (440.0, "A4"), (880.0, "A5"),
])
def test_detects_steady_tones_within_five_cents(tone, freq, note):
    got, name, conf, _cents = PitchDetector().detect(tone(freq)[:PITCH_FRAME_SIZE])
    assert name == note
    assert abs(cents_between(got, freq)) < 5.0
    assert conf > 0.9


def test_silence_and_noise_give_no_note():
    noise = np.random.default_rng(1).normal(0, 3000, PITCH_FRAME_SIZE).astype(np.int16)
    for frame in (np.zeros(PITCH_FRAME_SIZE, dtype=np.int16), noise):
        freq, name, _conf, cents = PitchDetector().detect(frame)
        assert (freq, name, cents) == (0.0, "--", 0.0)


def test_one_wrong_frame_does_not_change_the_reading(tone):
    det = PitchDetector()
    for _ in range(4):
        det.detect(tone(220.0)[:PITCH_FRAME_SIZE])
    freq, name, _conf, _cents = det.detect(tone(440.0)[:PITCH_FRAME_SIZE])
    assert name == "A3"
    assert freq == pytest.approx(220.0, rel=0.01)


def test_reset_forgets_history(tone):
    det = PitchDetector()
    for _ in range(5):
        det.detect(tone(220.0)[:PITCH_FRAME_SIZE])
    det.reset()
    assert det.detect(tone(440.0)[:PITCH_FRAME_SIZE])[1] == "A4"


def test_accurate_across_the_whole_range():
    # high notes only have a few samples per cycle, so they break first
    t = np.arange(PITCH_FRAME_SIZE) / SAMPLE_RATE
    for midi in range(39, 86):
        freq = 440.0 * 2 ** ((midi - 69) / 12)
        wave = sum(6000 / h * np.sin(2 * np.pi * freq * h * t)
                   for h in (1, 2, 3) if freq * h < SAMPLE_RATE / 2)
        got = PitchDetector().detect(wave.astype(np.int16))[0]
        assert abs(cents_between(got, freq)) < 3.0, f"{freq:.1f} Hz read as {got:.1f} Hz"
