"""Szegmens-adatmodell es a WhisperX JSON robusztus beolvasasa.

Tamogatott/elvart WhisperX mezok a nyers JSON 'segments' listajaban:
- start (float)   : szegmens kezdete masodpercben
- end (float)     : szegmens vege masodpercben
- text (str)      : felismert szoveg
- speaker (str)   : opcionalis beszelocimke, pl. 'SPEAKER_00'
- words (list)    : opcionalis szoszintu igazitas (nem kotelezo a pipeline-hoz)

Ha egy szegmensbol hianyzik a 'speaker', az alapertelmezetten SPEAKER_00 lesz,
hogy a leiratok kovetkezetesek maradjanak. Az ures szovegu szegmenseket
kihagyjuk, mert azok az LLM- es feliratkimenetben ertelmetlenek.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger("subtitle_pipeline")

DEFAULT_SPEAKER = "SPEAKER_00"


@dataclass
class Segment:
    start: float
    end: float
    speaker: str
    hu_raw: str
    hu_cleaned: Optional[str] = None
    en: Optional[str] = None


def _coerce_float(value, field: str, idx: int) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as e:
        raise ValueError(
            f"A(z) {idx}. szegmens '{field}' mezoje nem szam: {value!r}"
        ) from e


def load_segments_from_whisperx(raw_json_path: Path) -> List[Segment]:
    """Beolvassa a nyers WhisperX JSON-t es Segment listat ad vissza."""
    if not raw_json_path.exists():
        raise FileNotFoundError(f"WhisperX JSON nem talalhato: {raw_json_path}")

    with raw_json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        raw_segments = data.get("segments")
    elif isinstance(data, list):
        raw_segments = data  # ha valaki mar csak a listat mentette
    else:
        raw_segments = None

    if not isinstance(raw_segments, list):
        raise ValueError(
            "Ervenytelen WhisperX JSON: hianyzik vagy nem lista a 'segments' mezo."
        )

    segments: List[Segment] = []
    skipped = 0
    for idx, seg in enumerate(raw_segments):
        if not isinstance(seg, dict):
            raise ValueError(f"A(z) {idx}. szegmens nem objektum: {seg!r}")

        text = (seg.get("text") or "").strip()
        if not text:
            skipped += 1
            continue

        if "start" not in seg or "end" not in seg:
            raise ValueError(
                f"A(z) {idx}. szegmensbol hianyzik a 'start' vagy 'end' mezo."
            )

        start = _coerce_float(seg["start"], "start", idx)
        end = _coerce_float(seg["end"], "end", idx)
        speaker = seg.get("speaker") or DEFAULT_SPEAKER

        segments.append(Segment(start=start, end=end, speaker=speaker, hu_raw=text))

    if skipped:
        logger.info("%d ures szegmens kihagyva.", skipped)
    if not segments:
        raise ValueError("A WhisperX JSON nem tartalmazott hasznalhato szegmenst.")

    logger.info("%d hasznalhato szegmens betoltve.", len(segments))
    return segments


# --- JSON mentes/betoltes a koztes es vegso mesteradatokhoz ---

def save_cleaned_json(path: Path, segments: List[Segment]) -> None:
    records = [
        {
            "start": s.start,
            "end": s.end,
            "speaker": s.speaker,
            "hu_raw": s.hu_raw,
            "hu_cleaned": s.hu_cleaned,
        }
        for s in segments
    ]
    _write_json(path, records)


def save_translated_json(path: Path, segments: List[Segment]) -> None:
    records = [
        {
            "start": s.start,
            "end": s.end,
            "speaker": s.speaker,
            "hu_cleaned": s.hu_cleaned,
            "en": s.en,
        }
        for s in segments
    ]
    _write_json(path, records)


def save_final_json(path: Path, segments: List[Segment]) -> None:
    records = [
        {
            "start": s.start,
            "end": s.end,
            "speaker": s.speaker,
            "hu_raw": s.hu_raw,
            "hu_cleaned": s.hu_cleaned,
            "en": s.en,
        }
        for s in segments
    ]
    _write_json(path, records)


def _read_records(path: Path) -> list:
    if not path.exists():
        raise FileNotFoundError(f"Elvart JSON nem talalhato: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_segments_from_cleaned(cleaned_path: Path) -> List[Segment]:
    """A mar elkeszult javitott JSON-bol tolt (folytatas: csak forditas + export)."""
    cleaned = _read_records(cleaned_path)
    segments: List[Segment] = []
    for c in cleaned:
        segments.append(Segment(
            start=float(c["start"]),
            end=float(c["end"]),
            speaker=c.get("speaker") or DEFAULT_SPEAKER,
            hu_raw=c.get("hu_raw", ""),
            hu_cleaned=c.get("hu_cleaned"),
            en=None,
        ))
    if not segments:
        raise ValueError(f"A javitott JSON ures: {cleaned_path}")
    logger.info("%d szegmens betoltve a javitott JSON-bol.", len(segments))
    return segments


def load_segments_from_cleaned_and_translated(
    cleaned_path: Path, translated_path: Path
) -> List[Segment]:
    """Csak-export uzemmodhoz: a mar elkeszult JSON-okbol allitja ossze."""
    cleaned = _read_records(cleaned_path)
    translated = _read_records(translated_path)
    if len(cleaned) != len(translated):
        raise ValueError(
            f"A cleaned ({len(cleaned)}) es translated ({len(translated)}) "
            f"JSON elemszama elter; nem parosithatok."
        )

    segments: List[Segment] = []
    for c, t in zip(cleaned, translated):
        segments.append(Segment(
            start=float(c["start"]),
            end=float(c["end"]),
            speaker=c.get("speaker") or DEFAULT_SPEAKER,
            hu_raw=c.get("hu_raw", ""),
            hu_cleaned=c.get("hu_cleaned"),
            en=t.get("en"),
        ))
    return segments


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def save_raw_json(path: Path, result: dict) -> None:
    """A nyers WhisperX eredmeny mentese (UTF-8)."""
    _write_json(path, result)
