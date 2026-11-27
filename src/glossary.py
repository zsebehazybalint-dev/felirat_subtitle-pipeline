"""Opcionalis projekt-szoszedet betoltese.

Formatum: UTF-8 .txt, soronkent 'magyar kifejezes = angol megfelelo'.
Ures sorokat es '#' kezdetu megjegyzeseket kihagyunk.
A szoszedet KIZAROLAG a fordito promptba kerul (a javito lepesbe soha).
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple


def load_glossary(path: Optional[str]) -> List[Tuple[str, str]]:
    """Beolvassa a szoszedetet. Ha nincs megadva, ures listat ad vissza.

    Vissza: [(magyar, angol), ...]
    """
    if not path:
        return []

    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"A szoszedet fajl nem talalhato: {p}")

    entries: List[Tuple[str, str]] = []
    with p.open("r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(
                    f"Hibas szoszedet sor ({p}:{lineno}): hianyzik a '=' jel: {line!r}"
                )
            hu, en = line.split("=", 1)
            hu, en = hu.strip(), en.strip()
            if not hu or not en:
                raise ValueError(
                    f"Hibas szoszedet sor ({p}:{lineno}): ures oldal: {line!r}"
                )
            entries.append((hu, en))
    return entries


def format_glossary_for_prompt(entries: List[Tuple[str, str]]) -> str:
    """A szoszedetet a fordito promptba illesztheto szoveggel adja vissza."""
    if not entries:
        return ""
    lines = [f"- {hu} => {en}" for hu, en in entries]
    return "\n".join(lines)
