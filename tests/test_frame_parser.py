import numpy as np
import pytest

from app.config import FRAME_MAGIC, FRAME_TYPE_AUDIO, FRAME_TYPE_INFO
from app.core.serial_link import FrameParser


def frame(ftype, payload, checksum=None):
    if checksum is None:
        checksum = sum(payload) & 0xFF
    return FRAME_MAGIC + bytes([ftype]) + len(payload).to_bytes(2, "little") + payload + bytes([checksum])


def audio(*samples):
    return frame(FRAME_TYPE_AUDIO, np.array(samples, dtype="<i2").tobytes())


def samples_in(events):
    return [int(s) for kind, value in events if kind == "audio" for s in value]


def test_reads_audio_and_info_frames():
    events = FrameParser().feed(audio(1, -2, 32767) + frame(FRAME_TYPE_INFO, b"HELLO fw=2.0.2"))
    assert samples_in(events) == [1, -2, 32767]
    assert events[-1] == ("info", "HELLO fw=2.0.2")


@pytest.mark.parametrize("step", [1, 2, 3, 7])
def test_split_reads_give_the_same_result(step):
    stream = audio(1, 2, 3) + audio(4, 5) + audio(6)
    parser, events = FrameParser(), []
    for i in range(0, len(stream), step):
        events += parser.feed(stream[i:i + step])
    assert samples_in(events) == [1, 2, 3, 4, 5, 6]


def test_bad_checksum_is_dropped_and_the_next_frame_is_read():
    parser = FrameParser()
    good = audio(9)
    bad = frame(FRAME_TYPE_AUDIO, b"\x01\x00", checksum=0x55)
    assert samples_in(parser.feed(bad + good)) == [9]
    assert parser.bad_frames == 1


def test_oversized_length_is_skipped():
    parser = FrameParser()
    assert samples_in(parser.feed(FRAME_MAGIC + b"\x01\xff\xff" + audio(5))) == [5]
    assert parser.bad_frames == 1


def test_boot_log_junk_before_the_first_frame_is_ignored():
    parser = FrameParser()
    assert parser.feed(b"ets Jul 29 2019 12:21:46\r\nrst:0x1\r\n" * 20) == []
    assert samples_in(parser.feed(audio(3, 4))) == [3, 4]


def test_old_text_firmware_is_understood_and_clipped():
    parser = FrameParser()
    events = parser.feed(b"".join(b"%d\n" % n for n in [99999] + list(range(39))))
    assert parser.mode == "text"
    assert samples_in(events) == [32767] + list(range(39))


def test_binary_frames_win_over_text_mode():
    parser = FrameParser()
    parser.feed(b"12\n" * 40)
    assert samples_in(parser.feed(audio(8))) == [8]
    assert parser.mode == "binary"
