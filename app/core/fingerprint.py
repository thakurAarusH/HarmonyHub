"""
Landmark audio fingerprinting (the same idea Shazam published in 2003).

1. Spectrogram of the clip.
2. Peaks = points that are the loudest in their time/frequency neighbourhood.
3. Each peak is paired with a few peaks just after it; (f1, f2, dt) is a hash.
4. A query matches a track when many hashes agree on the same time offset.
"""

import collections
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import maximum_filter

from app.config import (
    FINGERPRINT_FFT_WINDOW, FINGERPRINT_FFT_HOP, FINGERPRINT_FAN_OUT,
    FINGERPRINT_MAX_PAIR_FRAMES,
)

MIN_BIN = 3                    # skip DC / sub-30 Hz rumble
NEIGHBOURHOOD = (9, 15)        # (frames, bins) a peak must dominate
PEAK_DB_ABOVE_MEDIAN = 10.0
MAX_PEAKS_PER_SECOND = 30


@dataclass
class Fingerprint:
    hashes: list = field(default_factory=list)   # [((f1, f2, dframes), anchor_frame)]
    n_peaks: int = 0
    duration_s: float = 0.0


def compute_spectrogram(samples: np.ndarray, sr: int,
                        window: int = FINGERPRINT_FFT_WINDOW,
                        hop: int = FINGERPRINT_FFT_HOP):
    samples = np.asarray(samples, dtype=np.float32)
    if len(samples) < window:
        return np.zeros((0, window // 2 + 1), dtype=np.float32)
    n_frames = 1 + (len(samples) - window) // hop
    idx = np.arange(window)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = samples[idx] * np.hanning(window).astype(np.float32)
    mag = np.abs(np.fft.rfft(frames, axis=1))
    return (20.0 * np.log10(mag + 1e-6)).astype(np.float32)


def pick_peaks(spec_db: np.ndarray, sr: int, hop: int = FINGERPRINT_FFT_HOP):
    """[(frame, bin)] of local maxima that stand out from the background."""
    if spec_db.size == 0:
        return []
    spec = spec_db[:, MIN_BIN:]
    local_max = maximum_filter(spec, size=NEIGHBOURHOOD, mode="constant", cval=-np.inf)
    floor = np.median(spec) + PEAK_DB_ABOVE_MEDIAN
    mask = (spec == local_max) & (spec > floor)
    frames, bins = np.nonzero(mask)
    strength = spec[frames, bins]

    duration = spec.shape[0] * hop / sr
    limit = max(10, int(duration * MAX_PEAKS_PER_SECOND))
    if len(frames) > limit:
        keep = np.argsort(strength)[-limit:]
        frames, bins = frames[keep], bins[keep]
    order = np.lexsort((bins, frames))
    return [(int(frames[i]), int(bins[i]) + MIN_BIN) for i in order]


def generate_hashes(peaks, fan_out: int = FINGERPRINT_FAN_OUT,
                    max_dframes: int = FINGERPRINT_MAX_PAIR_FRAMES):
    hashes = []
    for i, (t1, f1) in enumerate(peaks):
        count = 0
        for j in range(i + 1, len(peaks)):
            t2, f2 = peaks[j]
            dt = t2 - t1
            if dt <= 0:
                continue
            if dt > max_dframes:
                break
            hashes.append(((f1, f2, dt), t1))
            count += 1
            if count >= fan_out:
                break
    return hashes


def fingerprint_audio(samples: np.ndarray, sr: int) -> Fingerprint:
    spec = compute_spectrogram(samples, sr)
    peaks = pick_peaks(spec, sr)
    hashes = generate_hashes(peaks)
    duration = len(samples) / sr if sr > 0 else 0.0
    return Fingerprint(hashes=hashes, n_peaks=len(peaks), duration_s=duration)


def score_against_index(query_hashes, library_index: dict):
    """library_index: hash_key -> list of (track_id, anchor_frame).

    Returns [(track_id, score)] best first. A track's score is the largest
    number of hashes that agree on one time offset, which is what separates
    a real match from random hash collisions."""
    votes = collections.Counter()
    for key, query_frame in query_hashes:
        candidates = library_index.get(key)
        if not candidates:
            continue
        for track_id, lib_frame in candidates:
            votes[(track_id, int(lib_frame - query_frame))] += 1

    best_per_track = {}
    for (track_id, _offset), count in votes.items():
        if count > best_per_track.get(track_id, 0):
            best_per_track[track_id] = count
    return sorted(best_per_track.items(), key=lambda kv: kv[1], reverse=True)
