"""
YIN pitch detection. Pure DSP, no dataset, no training. Finds the
fundamental frequency of a periodic waveform by locating the lag at
which the signal most closely repeats itself.

The difference function is computed with an FFT autocorrelation and
cumulative sums instead of a Python loop over every lag, which makes a
detection on a 1024-sample frame take well under a millisecond.
"""
import collections
import numpy as np

from app.core.notes import freq_to_note_name
from app.config import (
    PITCH_MIN_FREQ, PITCH_MAX_FREQ, PITCH_THRESHOLD,
    PITCH_SMOOTHING_FRAMES, SAMPLE_RATE, SILENCE_RMS_THRESHOLD, REFERENCE_PITCH_HZ,
)


def _yin_difference(frame: np.ndarray, max_tau: int) -> np.ndarray:
    """d(tau) = sum_j (x_j - x_{j+tau})^2 for j in [0, n-tau), all tau at once."""
    n = len(frame)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    spec = np.fft.rfft(frame, size)
    acf = np.fft.irfft(spec * np.conj(spec), size)[:max_tau]
    sq = np.concatenate(([0.0], np.cumsum(frame ** 2)))
    taus = np.arange(max_tau)
    energy_head = sq[n - taus]              # sum x_j^2,      j < n - tau
    energy_tail = sq[n] - sq[taus]          # sum x_{j+tau}^2
    diff = energy_head + energy_tail - 2.0 * acf
    diff[0] = 0.0
    return np.maximum(diff, 0.0)


def _yin_cmnd(diff: np.ndarray) -> np.ndarray:
    cmnd = np.ones(len(diff), dtype=np.float64)
    running = np.cumsum(diff[1:])
    taus = np.arange(1, len(diff))
    with np.errstate(divide="ignore", invalid="ignore"):
        cmnd[1:] = np.where(running > 0, diff[1:] * taus / running, 1.0)
    return cmnd


def _yin_threshold(cmnd, threshold, min_tau):
    below = np.nonzero(cmnd[min_tau:] < threshold)[0]
    if len(below):
        tau = int(below[0]) + min_tau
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

    def __init__(self, sample_rate=SAMPLE_RATE, min_freq=PITCH_MIN_FREQ,
                 max_freq=PITCH_MAX_FREQ, threshold=PITCH_THRESHOLD,
                 smoothing=PITCH_SMOOTHING_FRAMES, silence_rms=SILENCE_RMS_THRESHOLD,
                 reference_hz=REFERENCE_PITCH_HZ):
        self.sr = sample_rate
        # analyse at 2x the input rate: at 8 kHz a 900 Hz period is only ~9
        # samples, too coarse for YIN's dip to show up reliably
        self.upsample = 2
        self.analysis_sr = sample_rate * self.upsample
        self.threshold = threshold
        self.silence = silence_rms
        self.reference_hz = reference_hz
        self.min_tau = max(2, int(self.analysis_sr / max_freq))
        self.max_tau = int(self.analysis_sr / min_freq) + 1
        self._freq_hist = collections.deque(maxlen=smoothing)
        self._note_hist = collections.deque(maxlen=smoothing)

    def reset(self):
        self._freq_hist.clear()
        self._note_hist.clear()

    def _miss(self, conf=0.0):
        self._freq_hist.append(0.0)
        self._note_hist.append("--")
        return 0.0, "--", conf, 0.0

    def detect(self, frame: np.ndarray):
        """Returns (freq_hz, note, confidence 0..1, cents off the nearest note)."""
        frame = frame.astype(np.float64)
        rms = float(np.sqrt(np.mean(frame ** 2)))
        if rms < self.silence:
            return self._miss()

        frame = frame - np.mean(frame)
        frame = np.fft.irfft(np.fft.rfft(frame), len(frame) * self.upsample) * self.upsample
        n = len(frame)
        max_tau = min(self.max_tau, n // 2)
        if max_tau <= self.min_tau:
            return 0.0, "--", 0.0, 0.0

        diff = _yin_difference(frame, max_tau)
        cmnd = _yin_cmnd(diff)
        tau = _yin_threshold(cmnd, self.threshold, self.min_tau)
        conf = max(0.0, 1.0 - float(cmnd[tau]))

        if conf < (1.0 - self.threshold * 2.5):
            return self._miss(conf)

        # interpolate on the raw difference function: the normalised curve is
        # skewed near small lags and reads high notes several cents sharp
        tau_r = _parabolic(diff, tau)
        freq = self.analysis_sr / tau_r if tau_r > 0 else 0.0

        if not (60.0 <= freq <= 1500.0):
            return self._miss()

        self._freq_hist.append(freq)
        recent = [f for f in self._freq_hist if f > 0]
        if not recent:
            return 0.0, "--", 0.0, 0.0

        # median over a short history kills octave blips without adding much lag
        smoothed = float(np.median(recent)) if len(recent) >= 3 else freq
        note, cents = freq_to_note_name(smoothed, self.reference_hz)

        self._note_hist.append(note)
        counts = collections.Counter(self._note_hist)
        best, cnt = counts.most_common(1)[0]
        stable = best if cnt >= len(self._note_hist) * 0.5 else "--"
        if stable == "--":
            cents = 0.0

        return smoothed, stable, conf, float(cents)
