import numpy as np
import pytest

from app.config import SAMPLE_RATE, SERIAL_CHUNK_SAMPLES as HOP, SILENCE_RMS_THRESHOLD
from app.core.classifier import SoundClassifier
from app.core.noise_floor import NoiseFloorTracker
from app.core.noise_reduction import SpectralNoiseReducer


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2)))


def run_reducer(samples):
    reducer = SpectralNoiseReducer(hop=HOP)
    n = len(samples) // HOP * HOP
    return np.concatenate([reducer.process(samples[i:i + HOP]) for i in range(0, n, HOP)])


def test_noise_reducer_lowers_steady_noise():
    noise = np.random.default_rng(2).normal(0, 400, SAMPLE_RATE * 4)
    out = run_reducer(noise)
    assert rms(out[-SAMPLE_RATE:]) < 0.6 * rms(noise[-SAMPLE_RATE:])


def test_noise_reducer_keeps_a_note_that_starts_after_the_noise(tone):
    noise = np.random.default_rng(3).normal(0, 100, SAMPLE_RATE * 4)
    signal = noise.copy()
    signal[SAMPLE_RATE * 3:] += tone(440.0, 1.0)
    out = run_reducer(signal)
    assert rms(out[-SAMPLE_RATE // 2:]) > 0.7 * rms(signal[-SAMPLE_RATE // 2:])


def test_noise_reducer_passes_odd_sized_chunks_through():
    chunk = np.arange(10, dtype=np.int16)
    assert np.array_equal(SpectralNoiseReducer(hop=HOP).process(chunk), chunk)


@pytest.mark.parametrize("level, expected", [
    (10, SILENCE_RMS_THRESHOLD),      # quiet room: never below the minimum
    (300, 600),                       # noisy room: twice the floor
    (5000, 1500),                     # loud music: capped
])
def test_noise_floor_follows_the_room(level, expected):
    tracker = NoiseFloorTracker(chunk_rate=SAMPLE_RATE / HOP)
    for _ in range(200):
        threshold = tracker.update(np.full(HOP, level, dtype=np.int16))
    assert threshold == pytest.approx(expected)


def test_classifier_basic_sounds(tone):
    clf = SoundClassifier()
    assert clf.classify(np.zeros(SAMPLE_RATE, dtype=np.int16)) == ("Silence", 1.0)
    assert clf.classify(tone(440.0))[0] == "Music"

    clap = np.zeros(SAMPLE_RATE)
    burst = np.random.default_rng(4).normal(0, 12000, 400) * np.exp(-np.arange(400) / 80)
    clap[3000:3400] = burst
    assert clf.classify(clap)[0] == "Clap"


def test_classifier_needs_a_quarter_second():
    assert SoundClassifier().classify(np.ones(SAMPLE_RATE // 4 - 1)) == ("-", 0.0)
