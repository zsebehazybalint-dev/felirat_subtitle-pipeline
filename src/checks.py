"""Elofeltetel-ellenorzesek: bemenet, ffmpeg, whisperx, Ollama es modellek.

Minden hiba ertheto, Windows-kompatibilis uzenetet ad.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import List

import requests

from .config import Config

logger = logging.getLogger("subtitle_pipeline")


class PreflightError(RuntimeError):
    """Valamely elofeltetel nem teljesult."""


def check_input_file(input_file: Path) -> None:
    if not input_file.exists():
        raise PreflightError(f"A bemeneti fajl nem talalhato: {input_file}")
    if not input_file.is_file():
        raise PreflightError(f"A bemeneti utvonal nem fajl: {input_file}")


def check_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise PreflightError(
            "Az 'ffmpeg' nem talalhato a PATH-ban. Ellenorizd: 'ffmpeg -version'."
        )
    logger.debug("ffmpeg elerheto a PATH-ban.")


def check_whisperx(require: bool) -> None:
    """Ellenorzi, hogy a whisperx importalhato-e (csak ha szukseg van ra)."""
    if not require:
        return
    try:
        import whisperx  # noqa: F401
    except Exception as e:  # noqa: BLE001
        raise PreflightError(
            "A 'whisperx' csomag nem importalhato. Aktivald a virtualis "
            f"kornyezetet es telepitsd a requirements.txt szerint. Reszlet: {e}"
        ) from e
    logger.debug("whisperx importalhato.")


def check_ollama(cfg: Config, needed_models: List[str], require: bool) -> None:
    """Ellenorzi az Ollama elerhetoseget es a szukseges modellek meglétet."""
    if not require:
        return

    tags_url = cfg.ollama_host.rstrip("/") + "/api/tags"
    try:
        resp = requests.get(tags_url, timeout=10)
    except requests.exceptions.ConnectionError as e:
        raise PreflightError(
            f"Nem sikerult csatlakozni az Ollamahoz ({cfg.ollama_host}). "
            "Fut az Ollama szolgaltatas? Inditsd el, majd probald: 'ollama list'."
        ) from e

    if resp.status_code != 200:
        raise PreflightError(
            f"Az Ollama /api/tags hibaval valaszolt ({resp.status_code})."
        )

    installed = {
        m.get("name", "") for m in resp.json().get("models", [])
    }
    # Az Ollama a ':latest'-et nem mindig irja ki; laza egyezest is nezunk.
    installed_base = {name.split(":")[0] for name in installed}

    missing = []
    for model in needed_models:
        base = model.split(":")[0]
        if model not in installed and base not in installed_base:
            missing.append(model)

    if missing:
        pulls = "\n".join(f"  ollama pull {m}" for m in sorted(set(missing)))
        raise PreflightError(
            "Hianyzo Ollama modell(ek): "
            f"{sorted(set(missing))}. Toltsd le oket:\n{pulls}"
        )
    logger.debug("Ollama elerheto, a szukseges modellek megvannak: %s", needed_models)


def check_openai(cfg: Config) -> None:
    """OpenAI-kompatibilis felhos backend elofeltetelei (kulcs + base_url)."""
    import os
    if not cfg.openai_base_url:
        raise PreflightError(
            "Az 'openai' backendhez hianyzik az 'openai_base_url' a configbol "
            "(pl. Gemini: https://generativelanguage.googleapis.com/v1beta/openai)."
        )
    if not os.getenv(cfg.api_key_env):
        raise PreflightError(
            f"Az 'openai' backendhez nincs beallitva a(z) '{cfg.api_key_env}' "
            "kornyezeti valtozo (az API-kulcs). Allitsd be, majd nyiss uj ablakot."
        )
    logger.debug("Felhos LLM backend rendben (base_url + %s megvan).", cfg.api_key_env)


def run_preflight(
    input_file: Path,
    cfg: Config,
    need_whisperx: bool,
    need_clean_llm: bool,
    need_translate_llm: bool,
) -> None:
    """Osszefogja az osszes ellenorzest a futasi mod szerint.

    Csak a ténylegesen hasznalt Ollama-modelleket ellenorzi: a javito modellt,
    ha lesz javitas, es a fordito modellt, ha lesz forditas (angol kimenet).
    """
    logger.info("Elofeltetelek ellenorzese...")
    check_input_file(input_file)
    check_ffmpeg()
    check_whisperx(require=need_whisperx)

    if need_clean_llm or need_translate_llm:
        if cfg.llm_provider == "openai":
            check_openai(cfg)
        else:
            models = set()
            if need_clean_llm:
                models.add(cfg.clean_model)
            if need_translate_llm:
                models.add(cfg.translate_model)
            check_ollama(cfg, sorted(models), require=True)
    logger.info("Minden elofeltetel rendben.")
