"""Olvashato HTML leirat export (onallo, UTF-8, minimalis beepitett CSS).

- Beszelonkent tagolt: az egymast koveto, azonos speaker cimkeju szegmenseket
  egyetlen bekezdesbe vonjuk ossze.
- A speaker cimket megjelenitjuk (pl. SPEAKER_00), mellette az adott
  megszolalas idotartama: (OO:PP:MM-OO:PP:MM).
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import List

from .segments import Segment


_CSS = """
:root { color-scheme: light dark; }
body {
  font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
  max-width: 820px; margin: 2rem auto; padding: 0 1rem;
  line-height: 1.6; color: #1a1a1a; background: #fafafa;
}
h1 { font-size: 1.4rem; border-bottom: 2px solid #ddd; padding-bottom: .4rem; }
.turn { margin: 1.1rem 0; }
.speaker {
  font-weight: 700; font-size: .8rem; letter-spacing: .04em;
  text-transform: uppercase; color: #2a6; margin-bottom: .2rem;
}
.speaker .time {
  font-weight: 400; color: #888; text-transform: none; letter-spacing: 0;
}
.text { margin: 0; }
@media (prefers-color-scheme: dark) {
  body { color: #eaeaea; background: #1b1b1b; }
  h1 { border-color: #444; }
  .speaker { color: #6c9; }
  .speaker .time { color: #999; }
}
""".strip()


def _fmt_hms(seconds: float) -> str:
    """Masodperc -> 'OO:PP:MM' (ora:perc:masodperc)."""
    if seconds is None or seconds < 0:
        seconds = 0.0
    total = int(round(seconds))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def _merge_consecutive(segments: List[Segment], field: str):
    """Osszevonja az egymast koveto azonos speaker szegmenseket.

    Vissza: [(speaker, start, end, osszevont_szoveg), ...] ahol a start az elso,
    az end az utolso osszevont szegmens idobelyege.
    """
    turns = []  # elemek: [speaker, [textek], start, end]
    for seg in segments:
        text = (getattr(seg, field) or "").strip()
        if not text:
            continue
        if turns and turns[-1][0] == seg.speaker:
            turns[-1][1].append(text)
            turns[-1][3] = seg.end
        else:
            turns.append([seg.speaker, [text], seg.start, seg.end])
    return [(spk, start, end, " ".join(parts)) for spk, parts, start, end in turns]


def write_html(path: Path, segments: List[Segment], field: str, title: str) -> None:
    """HTML leirat irasa. field: 'hu_cleaned' vagy 'en'."""
    path.parent.mkdir(parents=True, exist_ok=True)
    turns = _merge_consecutive(segments, field)

    parts = [
        "<!DOCTYPE html>",
        '<html lang="hu">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        f"<h1>{html.escape(title)}</h1>",
    ]

    for speaker, start, end, text in turns:
        time_range = f"{_fmt_hms(start)}-{_fmt_hms(end)}"
        parts.append('<div class="turn">')
        parts.append(
            f'<div class="speaker">{html.escape(speaker)} '
            f'<span class="time">({time_range})</span></div>'
        )
        parts.append(f'<p class="text">{html.escape(text)}</p>')
        parts.append("</div>")

    parts.append("</body>")
    parts.append("</html>")

    with path.open("w", encoding="utf-8") as f:
        f.write("\n".join(parts))
