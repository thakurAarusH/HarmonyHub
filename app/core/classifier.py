"""
app/core/classifier.py
========================
Rule-based sound classification: Silence / Speech / Clap / Music /
Drums. Uses RMS, onset counting, crest factor, zero-crossing rate,
spectral flatness, and spectral centroid — no training dataset, no ML
model. Unchanged from the proven implementation.
"""

import numpy as np

from app.config import SAMPLE_RATE, SILENCE_RMS_THRESHOLD


class SoundClassifier:
    def __init__(self, sr: int = SAMPLE_RATE):
        self.sr = sr

    def classify(self, window: np.ndarray):
        """Returns (label, confidence). label='-' means the window was
        too short to classify at all (not even silence)."""
        if len(window) < self.sr // 4:
            return "-", 0.0

        window = window.astype(np.float32)
        rms_total = float(np.sqrt(np.mean(window ** 2)))
        if rms_total < SILENCE_RMS_THRESHOLD:
            return "Silence", 1.0

        sub_len = int(0.02 * self.sr)
        sub_hop = int(0.01 * self.sr)
        energies = []
        for start in range(0, len(window) - sub_len, sub_hop):
            seg = window[start:start + sub_len]
            energies.append(np.sqrt(np.mean(seg ** 2)))
        energies = np.array(energies) if energies else np.array([rms_total])

        onset_thresh = max(SILENCE_RMS_THRESHOLD * 1.5, np.median(energies) * 1.8)
        onsets = 0
        for i in range(1, len(energies)):
            if energies[i] > onset_thresh and energies[i] > energies[i - 1] * 1.5:
                onsets += 1

        peak = float(np.max(np.abs(window)))
        crest_factor = peak / (rms_total + 1e-6)

        signs = np.sign(window)
        signs[signs == 0] = 1
        zcr = np.mean(signs[:-1] != signs[1:])

        fft_len = min(2048, len(window))
        spec = np.abs(np.fft.rfft(window[-fft_len:] * np.hanning(fft_len))) + 1e-9
        flatness = np.exp(np.mean(np.log(spec))) / np.mean(spec)
        freqs = np.fft.rfftfreq(fft_len, d=1.0 / self.sr)
        centroid = float(np.sum(freqs * spec) / np.sum(spec))

        if onsets <= 1 and crest_factor > 6.0:
            return "Clap", 0.8
        if onsets >= 3:
            return ("Drums" if flatness > 0.35 else "Music"), 0.7
        if 0.15 < zcr < 0.40 and flatness > 0.25 and 300 < centroid < 4200:
            return "Speech", 0.75
        if flatness < 0.25:
            return "Music", 0.6
        return "Unknown", 0.3
