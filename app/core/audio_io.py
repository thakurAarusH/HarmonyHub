import os
from datetime import datetime
from math import gcd

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from app.config import SAMPLE_RATE, RECORDINGS_DIR

AUDIO_FILE_FILTER = "Audio files (*.wav *.flac *.ogg *.mp3 *.aiff *.aif)"


def load_audio(path: str, target_sr: int = SAMPLE_RATE, max_seconds: float = None) -> np.ndarray:
    """Read any file libsndfile understands as mono int16 at target_sr."""
    with sf.SoundFile(path) as f:
        frames = -1 if max_seconds is None else int(max_seconds * f.samplerate)
        data = f.read(frames=frames, dtype="float32", always_2d=True)
        sr = f.samplerate
    mono = data.mean(axis=1)
    if sr != target_sr:
        g = gcd(int(sr), int(target_sr))
        mono = resample_poly(mono, target_sr // g, sr // g)
    peak = float(np.max(np.abs(mono))) if len(mono) else 0.0
    if peak > 1.0:
        mono = mono / peak
    return (np.clip(mono, -1.0, 1.0) * 32767).astype(np.int16)


def list_recordings(directory: str = RECORDINGS_DIR):
    """Newest first: [{path, name, size, duration_s, modified}]"""
    items = []
    if not os.path.isdir(directory):
        return items
    for name in os.listdir(directory):
        if not name.lower().endswith(".wav"):
            continue
        path = os.path.join(directory, name)
        try:
            info = sf.info(path)
            duration = info.frames / info.samplerate if info.samplerate else 0.0
        except RuntimeError:
            duration = 0.0
        stat = os.stat(path)
        items.append({
            "path": path,
            "name": name,
            "size": stat.st_size,
            "duration_s": duration,
            "modified": datetime.fromtimestamp(stat.st_mtime),
        })
    items.sort(key=lambda r: r["modified"], reverse=True)
    return items
