"""Concatenate Layer III MP3 clips with silent frames in between (no ffmpeg)."""

from __future__ import annotations

import math

_BITRATES_V1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_BITRATES_V2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_SAMPLE_RATES_V1 = (44100, 48000, 32000)


class Mp3Error(ValueError):
    pass


def _frame_info(header: bytes) -> tuple[int, int, int] | None:
    """(frame_len, samples_per_frame, sample_rate) for a Layer III header, else None."""
    if len(header) < 4 or header[0] != 0xFF or header[1] & 0xE0 != 0xE0:
        return None
    version = (header[1] >> 3) & 3  # 3 = MPEG1, 2 = MPEG2, 0 = MPEG2.5
    layer = (header[1] >> 1) & 3
    bitrate_idx = header[2] >> 4
    rate_idx = (header[2] >> 2) & 3
    if version == 1 or layer != 1 or bitrate_idx in (0, 15) or rate_idx == 3:
        return None
    mpeg1 = version == 3
    bitrate = (_BITRATES_V1 if mpeg1 else _BITRATES_V2)[bitrate_idx] * 1000
    sample_rate = _SAMPLE_RATES_V1[rate_idx] // {3: 1, 2: 2, 0: 4}[version]
    padding = (header[2] >> 1) & 1
    frame_len = (144 if mpeg1 else 72) * bitrate // sample_rate + padding
    return frame_len, (1152 if mpeg1 else 576), sample_rate


def _strip_tags(data: bytes) -> bytes:
    if data[:3] == b"ID3" and len(data) >= 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        size += 20 if data[5] & 0x10 else 10
        data = data[size:]
    if len(data) >= 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


def _audio(data: bytes) -> tuple[bytes, bytes]:
    """(frames starting at the first confirmed frame, its 4-byte header)."""
    data = _strip_tags(data)
    for offset in range(min(len(data), 8192)):
        info = _frame_info(data[offset : offset + 4])
        if info is None:
            continue
        nxt = offset + info[0]
        if nxt + 4 <= len(data) and _frame_info(data[nxt : nxt + 4]) is None:
            continue
        return data[offset:], data[offset : offset + 4]
    raise Mp3Error("no MPEG Layer III frames found")


def _compatible(a: bytes, b: bytes) -> bool:
    # same version / layer, sample rate and channel mode
    return (a[1] & 0xFE) == (b[1] & 0xFE) and (a[2] & 0x0C) == (b[2] & 0x0C) and (a[3] & 0xC0) == (b[3] & 0xC0)


def silence_frames(header: bytes, pause_ms: int) -> bytes:
    """Zeroed Layer III frames (main_data_begin=0, global_gain=0) decode as silence."""
    template = bytes((header[0], header[1] | 0x01, header[2] & ~0x02 & 0xFF, header[3]))
    info = _frame_info(template)
    if info is None:
        raise Mp3Error("bad frame header")
    frame_len, samples, sample_rate = info
    count = math.ceil(max(pause_ms, 0) / 1000 * sample_rate / samples)
    return (template + bytes(frame_len - 4)) * count


def concat_with_pause(first: bytes, second: bytes, pause_ms: int) -> bytes:
    first_audio, first_header = _audio(first)
    second_audio, second_header = _audio(second)
    if not _compatible(first_header, second_header):
        raise Mp3Error("clips use different MP3 formats")
    return first_audio + silence_frames(first_header, pause_ms) + second_audio
