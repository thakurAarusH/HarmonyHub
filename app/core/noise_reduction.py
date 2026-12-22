import numpy as np


class SpectralNoiseReducer:
    """Spectral subtraction with a minimum-statistics noise estimate.

    The noise profile is, per frequency bin, a low percentile of the last few
    seconds of magnitudes. Steady noise (fan hiss, mains hum, USB whine) is
    present in every frame and is learned; music and speech come and go in
    any single bin, so they mostly are not. No loudness gate is needed, which
    matters on real hardware where the room is never "silent"."""

    def __init__(self, hop: int, over_subtraction: float = 1.6, spectral_floor: float = 0.06,
                 history_s: float = 3.0, sample_rate: int = 8000, percentile: float = 10.0,
                 update_every: int = 8):
        self.hop = hop
        self.frame_size = hop * 2
        self.window = np.hanning(self.frame_size).astype(np.float32)
        self.prev_input = np.zeros(hop, dtype=np.float32)
        self.overlap_out = np.zeros(hop, dtype=np.float32)
        self.over_subtraction = over_subtraction
        self.spectral_floor = spectral_floor
        self.percentile = percentile
        self.update_every = update_every

        n_frames = max(16, int(history_s * sample_rate / hop))
        self._history = np.zeros((n_frames, hop + 1), dtype=np.float32)
        self._head = 0
        self._filled = 0
        self.noise_mag = None

    def _learn(self, mag: np.ndarray):
        self._history[self._head] = mag
        self._head = (self._head + 1) % len(self._history)
        self._filled = min(self._filled + 1, len(self._history))
        # wait for ~0.5 s of history, then re-estimate a few times a second
        if self._filled >= 32 and self._head % self.update_every == 0:
            self.noise_mag = np.percentile(self._history[:self._filled], self.percentile, axis=0)

    def process(self, chunk: np.ndarray) -> np.ndarray:
        chunk = chunk.astype(np.float32)
        if len(chunk) != self.hop:
            return chunk

        analysis = np.concatenate([self.prev_input, chunk])
        self.prev_input = chunk

        spectrum = np.fft.rfft(analysis * self.window)
        mag = np.abs(spectrum).astype(np.float32)
        self._learn(mag)

        if self.noise_mag is not None:
            gain = np.maximum(1.0 - self.over_subtraction * self.noise_mag / (mag + 1e-9),
                              self.spectral_floor)
            spectrum = spectrum * gain

        clean_time = np.fft.irfft(spectrum, n=self.frame_size).astype(np.float32)
        out = clean_time[:self.hop] + self.overlap_out
        self.overlap_out = clean_time[self.hop:]
        return out
