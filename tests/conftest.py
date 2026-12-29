import os

# The interface tests run without a screen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

from app.config import SAMPLE_RATE


@pytest.fixture
def tone():
    """tone(freq, seconds, amplitude) -> int16 sine wave at the app's sample rate."""
    def make(freq, seconds=1.0, amplitude=8000):
        t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
        return (amplitude * np.sin(2 * np.pi * freq * t)).astype(np.int16)
    return make
