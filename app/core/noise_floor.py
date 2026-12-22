import collections

import numpy as np

from app.config import SILENCE_RMS_THRESHOLD


class NoiseFloorTracker:
    """Learns how loud "quiet" is in this room.

    A fixed silence threshold breaks on real hardware: a fan, mains hum or a
    desk vibration can sit well above it, so nothing is ever treated as
    silence and the noise reducer never gets to learn. This keeps the last
    few seconds of chunk levels and puts the gate a little above the quiet
    end of them."""

    def __init__(self, chunk_rate: float, window_s: float = 4.0,
                 margin: float = 2.0, minimum: float = SILENCE_RMS_THRESHOLD,
                 maximum: float = 1500.0):
        self._levels = collections.deque(maxlen=max(8, int(window_s * chunk_rate)))
        self._update_every = max(1, int(chunk_rate / 4))     # re-estimate 4x a second
        self._count = 0
        self.margin = margin
        self.minimum = minimum
        self.maximum = maximum        # long loud music must not lift the gate over quiet notes
        self.floor = 0.0
        self.threshold = minimum

    def update(self, chunk: np.ndarray) -> float:
        self._levels.append(float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))))
        self._count += 1
        if self._count % self._update_every == 0 and len(self._levels) >= 8:
            self.floor = float(np.percentile(self._levels, 10))
            self.threshold = min(self.maximum, max(self.minimum, self.floor * self.margin))
        return self.threshold
