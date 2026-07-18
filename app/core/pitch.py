"""
app/core/pitch.py
===================
YIN pitch detection. Pure DSP — no dataset, no training. Finds the
fundamental frequency of a periodic waveform by locating the lag at
which the signal most closely repeats itself. This is the exact
algorithm from the proven dashboard, unchanged.
"""

import collections
import numpy as np

from app.core.notes import freq_to_note_name
from app.config import (
    PITCH_MIN_FREQ, PITCH_MAX_FREQ, PITCH_THRESHOLD,
    PITCH_SMOOTHING_FRAMES, SAMPLE_RATE, SILENCE_RMS_THRESHOLD,
)


def _yin_difference(frame, max_tau):
    n = len(frame)
    diff = np.zeros(max_tau, dtype=np.float64)
    for tau in range(1, max_tau):
        diff[tau] = np.sum((frame[:n - tau] - frame[tau:n]) ** 2)
    return diff


def _yin_cmnd(diff):
    cmnd = np.zeros(len(diff), dtype=np.float64)
    cmnd[0] = 1.0
    running = 0.0
    for tau in range(1, len(diff)):
        running += diff[tau]
        cmnd[tau] = diff[tau] * tau / running if running > 0 else 0.0
    return cmnd


def _yin_threshold(cmnd, threshold, min_tau):
    for tau in range(min_tau, len(cmnd)):
        if cmnd[tau] < threshold:
            while tau + 1 < len(cmnd) and cmnd[tau + 1] < cmnd[tau]:
                tau += 1
            return tau
    return int(np.argmin(cmnd[min_tau:])) + min_tau


def _parabolic(cmnd, tau):
    if tau <= 0 or tau >= len(cmnd) - 1:
        return float(tau)
    denom = cmnd[tau - 1] - 2 * cmnd[tau] + cmnd[tau + 1]
    if denom == 0:
        return float(tau)
    delta = 0.5 * (cmnd[tau - 1] - cmnd[tau + 1]) / denom
    return tau + max(-1.0, min(1.0, delta))


class PitchDetector:
    """YIN with temporal smoothing (median) and majority-vote note
    names so the displayed note doesn't flicker frame to frame."""

    def __init__(self, sample_rate=SAMPLE_RATE, min_freq=PITCH_MIN_FREQ,
                 max_freq=PITCH_MAX_FREQ, threshold=PITCH_THRESHOLD,
                 smoothing=PITCH_SMOOTHING_FRAMES, silence_rms=SILENCE_RMS_THRESHOLD):
        self.sr = sample_rate
        self.threshold = threshold
        self.silence = silence_rms
        self.min_tau = max(2, int(sample_rate / max_freq))
        self.max_tau = int(sample_rate / min_freq) + 1
        self._freq_hist = collections.deque(maxlen=smoothing)
        self._note_hist = collections.deque(maxlen=smoothing)

    def reset(self):
        """Clear history. Call when switching pages/instruments so old
        pitch history doesn't bleed into a freshly opened Tuner page."""
        self._freq_hist.clear()
        self._note_hist.clear()

    def detect(self, frame: np.ndarray):
        """Returns (freq_hz, note_str, confidence).
        freq=0 / note='--' means silence or no clear pitch found."""
        frame = frame.astype(np.float64)
        rms = float(np.sqrt(np.mean(frame ** 2)))
        if rms < self.silence:
            self._freq_hist.append(0.0)
            self._note_hist.append("--")
            return 0.0, "--", 0.0

        frame = frame - np.mean(frame)
        n = len(frame)
        max_tau = min(self.max_tau, n // 2)
        if max_tau <= self.min_tau:
            return 0.0, "--", 0.0

        diff = _yin_difference(frame, max_tau)
        cmnd = _yin_cmnd(diff)
        tau = _yin_threshold(cmnd, self.threshold, self.min_tau)
        conf = max(0.0, 1.0 - float(cmnd[tau]))

        if conf < (1.0 - self.threshold * 2.5):
            self._freq_hist.append(0.0)
            self._note_hist.append("--")
            return 0.0, "--", conf

        tau_r = _parabolic(cmnd, tau)
        freq = self.sr / tau_r if tau_r > 0 else 0.0

        if not (60.0 <= freq <= 1500.0):
            self._freq_hist.append(0.0)
            self._note_hist.append("--")
            return 0.0, "--", 0.0

        self._freq_hist.append(freq)
        recent = [f for f in self._freq_hist if f > 0]
        if not recent:
            return 0.0, "--", 0.0

        smoothed = float(np.median(recent))
        note, _ = freq_to_note_name(smoothed)

        self._note_hist.append(note)
        counts = collections.Counter(self._note_hist)
        best, cnt = counts.most_common(1)[0]
        stable = best if cnt >= len(self._note_hist) * 0.5 else "--"

        return smoothed, stable, conf
