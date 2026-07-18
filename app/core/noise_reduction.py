"""
app/core/noise_reduction.py
=============================
Overlap-add spectral subtraction. Learns the noise floor during
silence, subtracts it from every subsequent frame. Unchanged from the
proven implementation.
"""

import numpy as np

from app.config import SILENCE_RMS_THRESHOLD


class SpectralNoiseReducer:
    def __init__(self, hop: int, over_subtraction: float = 1.6, spectral_floor: float = 0.06):
        self.hop = hop
        self.frame_size = hop * 2
        self.window = np.hanning(self.frame_size).astype(np.float32)
        self.prev_input = np.zeros(hop, dtype=np.float32)
        self.overlap_out = np.zeros(hop, dtype=np.float32)
        self.noise_mag = None
        self.alpha = 0.95
        self.over_subtraction = over_subtraction
        self.spectral_floor = spectral_floor

    def _update_noise_estimate(self, mag):
        if self.noise_mag is None:
            self.noise_mag = mag.copy()
        else:
            self.noise_mag = self.alpha * self.noise_mag + (1 - self.alpha) * mag

    def process(self, chunk: np.ndarray) -> np.ndarray:
        chunk = chunk.astype(np.float32)
        if len(chunk) != self.hop:
            return chunk

        analysis = np.concatenate([self.prev_input, chunk])
        self.prev_input = chunk

        windowed = analysis * self.window
        spectrum = np.fft.rfft(windowed)
        mag = np.abs(spectrum)
        phase = np.angle(spectrum)

        if np.sqrt(np.mean(chunk ** 2)) < SILENCE_RMS_THRESHOLD:
            self._update_noise_estimate(mag)

        if self.noise_mag is not None:
            clean_mag = np.maximum(
                mag - self.over_subtraction * self.noise_mag,
                self.spectral_floor * mag)
        else:
            clean_mag = mag

        clean_spectrum = clean_mag * np.exp(1j * phase)
        clean_time = np.fft.irfft(clean_spectrum, n=self.frame_size).astype(np.float32)

        out = clean_time[:self.hop] + self.overlap_out
        self.overlap_out = clean_time[self.hop:]
        return out
