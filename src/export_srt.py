"""Szabvanyos, idobelyeges SRT export (UTF-8).

A nezoknek szant SRT-ben NEM jelenik meg a SPEAKER_XX cimke.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from .segments import Segment


def _format_timestamp(seconds: float) -> str:
    """Masodperc -> 'HH:MM:SS,mmm' SRT idobelyeg."""
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path: Path, segments: List[Segment], field: str) -> None:
    """SRT irasa. field: 'hu_cleaned' vagy 'en'."""
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks: List[str] = []
    for i, seg in enumerate(segments, start=1):
        text = getattr(seg, field) or ""
        text = text.strip()
        start = _format_timestamp(seg.start)
        end = _format_timestamp(seg.end)
        blocks.append(f"{i}\n{start} --> {end}\n{text}\n")

    content = "\n".join(blocks)
    with path.open("w", encoding="utf-8") as f:
        f.write(content)
