import collections
from dataclasses import dataclass, field

import numpy as np

from app.config import (
    FINGERPRINT_FFT_WINDOW, FINGERPRINT_FFT_HOP, FINGERPRINT_FAN_OUT,
    FINGERPRINT_MAX_PAIR_DELTA_S,
)

FREQ_BANDS = [(0, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, 513)]
PEAK_PROMINENCE = 3.0  


@dataclass
class Fingerprint:
    hashes: list = field(default_factory=list)
    n_peaks: int = 0
    duration_s: float = 0.0


def compute_spectrogram(samples: np.ndarray, sr: int,
                         window: int = FINGERPRINT_FFT_WINDOW,
                         hop: int = FINGERPRINT_FFT_HOP):
    n_frames = 1 + max(0, (len(samples) - window) // hop)
    if n_frames <= 0:
        return np.zeros((0, window // 2 + 1), dtype=np.float32), np.array([], dtype=np.float64)
    win = np.hanning(window).astype(np.float32)
    frames = np.zeros((n_frames, window), dtype=np.float32)
    samples = samples.astype(np.float32, copy=False)
    for i in range(n_frames):
        s = i * hop
        frames[i] = samples[s:s + window] * win
    spectrum = np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32)
    times = np.arange(n_frames) * (hop / sr)
    return spectrum, times


def pick_peaks(spectrum: np.ndarray, times: np.ndarray):
    peaks = []
    for i in range(spectrum.shape[0]):
        frame = spectrum[i]
        frame_mean = float(frame.mean()) + 1e-9
        for lo, hi in FREQ_BANDS:
            hi = min(hi, len(frame))
            if hi <= lo:
                continue
            band = frame[lo:hi]
            local_idx = int(np.argmax(band))
            mag = float(band[local_idx])
            if mag > frame_mean * PEAK_PROMINENCE:
                peaks.append((float(times[i]), lo + local_idx))
    return peaks


def generate_hashes(peaks, fan_out: int = FINGERPRINT_FAN_OUT,
                     max_delta_s: float = FINGERPRINT_MAX_PAIR_DELTA_S):
    hashes = []
    peaks_sorted = sorted(peaks, key=lambda p: p[0])
    for i, (t1, f1) in enumerate(peaks_sorted):
        count = 0
        for j in range(i + 1, len(peaks_sorted)):
            t2, f2 = peaks_sorted[j]
            dt = t2 - t1
            if dt <= 0:
                continue
            if dt > max_delta_s:
                break   
            key = (f1, f2, int(dt * 100))   # 10ms resolution
            hashes.append((key, t1))
            count += 1
            if count >= fan_out:
                break
    return hashes


def fingerprint_audio(samples: np.ndarray, sr: int) -> Fingerprint:
    spectrum, times = compute_spectrogram(samples, sr)
    peaks = pick_peaks(spectrum, times)
    hashes = generate_hashes(peaks)
    duration = len(samples) / sr if sr > 0 else 0.0
    return Fingerprint(hashes=hashes, n_peaks=len(peaks), duration_s=duration)


def score_against_index(query_hashes, library_index: dict):
    """library_index: hash_key -> list of (track_id, anchor_time).
    Returns (best_track_id, best_score) or (None, 0) if no hash matched
    anything in the library at all."""
    votes = collections.Counter()
    for key, query_time in query_hashes:
        candidates = library_index.get(key)
        if not candidates:
            continue
        for track_id, lib_time in candidates:
            offset_bin = round((lib_time - query_time) * 10)   # 100ms resolution
            votes[(track_id, offset_bin)] += 1
    if not votes:
        return None, 0
    (track_id, _offset), count = votes.most_common(1)[0]
    return track_id, count
