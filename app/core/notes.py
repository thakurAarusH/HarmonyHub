import numpy as np

from app.config import REFERENCE_PITCH_HZ

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _build_note_table(a4: float = REFERENCE_PITCH_HZ):
    table = {}
    for midi in range(21, 109):   # A0 (21) to C8 (108) — full piano range
        freq = a4 * (2 ** ((midi - 69) / 12.0))
        name = NOTE_NAMES[midi % 12]
        octave = (midi // 12) - 1
        table[f"{name}{octave}"] = freq
    return table


NOTE_TABLE = _build_note_table()


def freq_to_note_name(freq: float, a4: float = REFERENCE_PITCH_HZ):
    """Nearest note name and how many cents freq is away from it."""
    if freq <= 0:
        return "--", 0.0
    midi = 69 + 12 * np.log2(freq / a4)
    midi_round = int(round(midi))
    note = NOTE_NAMES[midi_round % 12]
    octave = (midi_round // 12) - 1
    cents = (midi - midi_round) * 100
    return f"{note}{octave}", float(cents)


def note_name_to_freq(note: str, a4: float = REFERENCE_PITCH_HZ):
    base = NOTE_TABLE.get(note)
    if base is None:
        return None
    return base * a4 / REFERENCE_PITCH_HZ


def cents_between(freq: float, target: float) -> float:
    if freq <= 0 or target <= 0:
        return 0.0
    return float(1200.0 * np.log2(freq / target))
