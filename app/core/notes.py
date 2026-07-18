"""
app/core/notes.py
===================
Musical note naming utilities. Pure math — a MIDI note table and a
Hz-to-note-name converter. No dependencies beyond numpy, no Qt.
"""

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _build_note_table():
    table = {}
    for midi in range(21, 109):   # A0 (21) to C8 (108) — full piano range
        freq = 440.0 * (2 ** ((midi - 69) / 12.0))
        name = NOTE_NAMES[midi % 12]
        octave = (midi // 12) - 1
        table[f"{name}{octave}"] = freq
    return table


NOTE_TABLE = _build_note_table()
NOTE_FREQS = np.array(list(NOTE_TABLE.values()))
NOTE_LABELS = list(NOTE_TABLE.keys())


def freq_to_note_name(freq: float):
    """freq (Hz) -> (note_str, cents_deviation).
    cents=0 means perfectly in tune, otherwise roughly ±50.
    Returns ("--", 0.0) for freq <= 0."""
    if freq <= 0:
        return "--", 0.0
    midi = 69 + 12 * np.log2(freq / 440.0)
    midi_round = round(midi)
    note = NOTE_NAMES[midi_round % 12]
    octave = (midi_round // 12) - 1
    cents = (midi - midi_round) * 100
    return f"{note}{octave}", cents


def note_name_to_freq(note: str):
    """Reverse lookup, e.g. 'A4' -> 440.0. Returns None if not found.
    Used by the Tuner page for reference-pitch / target-note display."""
    return NOTE_TABLE.get(note)
