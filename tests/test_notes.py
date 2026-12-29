import pytest

from app.core.notes import NOTE_TABLE, cents_between, freq_to_note_name, note_name_to_freq


@pytest.mark.parametrize("freq, note", [(440.0, "A4"), (261.63, "C4"), (82.41, "E2"), (27.5, "A0")])
def test_known_frequencies_map_to_notes(freq, note):
    name, cents = freq_to_note_name(freq)
    assert name == note
    assert abs(cents) < 1.0


def test_every_note_survives_a_round_trip():
    for name, freq in NOTE_TABLE.items():
        back, cents = freq_to_note_name(freq)
        assert back == name
        assert cents == pytest.approx(0.0, abs=1e-6)


def test_cents_show_sharp_and_flat():
    assert freq_to_note_name(440.0 * 2 ** (20 / 1200))[1] == pytest.approx(20.0)
    assert freq_to_note_name(440.0 * 2 ** (-20 / 1200))[1] == pytest.approx(-20.0)


def test_reference_pitch_shifts_the_scale():
    assert freq_to_note_name(432.0, a4=432.0) == ("A4", pytest.approx(0.0))
    assert note_name_to_freq("A4", a4=432.0) == pytest.approx(432.0)


def test_invalid_input_is_handled():
    assert freq_to_note_name(0) == ("--", 0.0)
    assert note_name_to_freq("H9") is None
    assert cents_between(0, 440) == 0.0
    assert cents_between(880, 440) == pytest.approx(1200.0)
