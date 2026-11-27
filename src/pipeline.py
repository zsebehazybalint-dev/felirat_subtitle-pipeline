"""A teljes pipeline osszefogasa: transzkripcio -> javitas -> forditas -> export.

A WhisperX, a magyar javitas es a forditas EGYSZER fut le; csak az export
agazik kette a --mode szerint.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .config import Config
from .glossary import load_glossary, format_glossary_for_prompt
from .llm import LLMProcessor
from .prompts import (
    CLEAN_SYSTEM_PROMPT,
    build_translate_system_prompt,
    build_batch_user_prompt,
)
from .segments import (
    Segment,
    load_segments_from_whisperx,
    load_segments_from_cleaned,
    load_segments_from_cleaned_and_translated,
    save_raw_json,
    save_cleaned_json,
    save_translated_json,
    save_final_json,
)
from . import export_srt, export_html

logger = logging.getLogger("subtitle_pipeline")


@dataclass
class OutputPaths:
    raw: Path
    cleaned: Path
    translated: Path
    final_hu: Path
    final_en: Path
    srt_hu: Path
    srt_en: Path
    html_hu: Path
    html_en: Path

    @classmethod
    def build(cls, output_dir: Path, base: str) -> "OutputPaths":
        return cls(
            raw=output_dir / f"{base}_whisperx_raw.json",
            cleaned=output_dir / f"{base}_hu_llm_cleaned.json",
            translated=output_dir / f"{base}_en_llm_translated.json",
            final_hu=output_dir / f"{base}_hu_final.json",
            final_en=output_dir / f"{base}_en_final.json",
            srt_hu=output_dir / f"{base}_hu.srt",
            srt_en=output_dir / f"{base}_en.srt",
            html_hu=output_dir / f"{base}_hu_transcript.html",
            html_en=output_dir / f"{base}_en_transcript.html",
        )


def _llm_api_key(cfg: Config) -> str:
    """A felhos API kulcs a kornyezeti valtozobol (openai provider eseten)."""
    if cfg.llm_provider != "openai":
        return ""
    key = os.getenv(cfg.api_key_env, "")
    if not key:
        if os.name == "nt":
            hint = f'setx {cfg.api_key_env} "..."  (majd nyiss uj ablakot)'
        else:
            hint = (
                f"echo 'export {cfg.api_key_env}=...' >> ~/.felirat_env"
                "  (majd nyiss uj terminalt)"
            )
        raise RuntimeError(
            f"A(z) '{cfg.api_key_env}' kornyezeti valtozo ures/nincs beallitva, "
            "pedig a config 'openai' backendet ker. Allitsd be az API-kulcsot: "
            f"{hint}"
        )
    if not cfg.openai_base_url:
        raise RuntimeError(
            "Hianyzik az 'openai_base_url' a configbol (pl. Gemini: "
            "https://generativelanguage.googleapis.com/v1beta/openai)."
        )
    return key


def _make_clean_processor(cfg: Config) -> LLMProcessor:
    return LLMProcessor(
        host=cfg.ollama_host,
        model=cfg.clean_model,
        system_prompt=CLEAN_SYSTEM_PROMPT,
        build_user_prompt=build_batch_user_prompt,
        batch_size=cfg.llm_batch_size,
        num_ctx=cfg.num_ctx,
        temperature=cfg.temperature,
        disable_thinking=cfg.disable_thinking,
        timeout=cfg.llm_timeout,
        label="javitas",
        provider=cfg.llm_provider,
        openai_base_url=cfg.openai_base_url,
        api_key=_llm_api_key(cfg),
    )


def _make_translate_processor(cfg: Config, glossary_path: Optional[str]) -> LLMProcessor:
    entries = load_glossary(glossary_path)
    if entries:
        logger.info("Szoszedet betoltve: %d bejegyzes.", len(entries))
    glossary_block = format_glossary_for_prompt(entries)
    system_prompt = build_translate_system_prompt(glossary_block)
    return LLMProcessor(
        host=cfg.ollama_host,
        model=cfg.translate_model,
        system_prompt=system_prompt,
        build_user_prompt=build_batch_user_prompt,
        batch_size=cfg.llm_batch_size,
        num_ctx=cfg.num_ctx,
        temperature=cfg.temperature,
        disable_thinking=cfg.disable_thinking,
        timeout=cfg.llm_timeout,
        label="forditas",
        provider=cfg.llm_provider,
        openai_base_url=cfg.openai_base_url,
        api_key=_llm_api_key(cfg),
    )


def _produce_segments(
    input_file: Path,
    cfg: Config,
    paths: OutputPaths,
    from_json: Optional[str],
    export_only: bool,
    reuse_cleaned: bool,
    lang: str,
    no_clean: bool,
    glossary_path: Optional[str],
) -> List[Segment]:
    """Eloallitja a szegmenslistat. lang: 'both' | 'hu' | 'en'.

    lang='hu' eseten a forditas (angol) lepes NEM fut le.
    no_clean=True eseten a magyar javito LLM-lepes NEM fut: a nyers WhisperX
    szoveg lesz a 'hu_cleaned' is (eleg a WhisperX-leirat).
    """
    need_translation = lang in ("both", "en")

    if export_only:
        logger.info(
            "Csak-export uzemmod: a meglevo cleaned/translated JSON ujrahasznalasa."
        )
        if need_translation:
            return load_segments_from_cleaned_and_translated(
                paths.cleaned, paths.translated
            )
        # Csak magyar: eleg a javitott JSON.
        return load_segments_from_cleaned(paths.cleaned)

    if reuse_cleaned:
        logger.info(
            "Folytatas a meglevo javitott JSON-bol (WhisperX es javitas nem fut)."
        )
        segments = load_segments_from_cleaned(paths.cleaned)
        if need_translation:
            translate_proc = _make_translate_processor(cfg, glossary_path)
            english = translate_proc.process([s.hu_cleaned for s in segments])
            for seg, text in zip(segments, english):
                seg.en = text
            save_translated_json(paths.translated, segments)
            logger.info("Angol forditas JSON mentve: %s", paths.translated)
        return segments

    # 1) Nyers szegmensek megszerzese
    if from_json:
        raw_path = Path(from_json)
        logger.info("WhisperX kihagyva, meglevo JSON hasznalata: %s", raw_path)
        # A per-felvetel mappa legyen onallo: masoljuk be a nyers JSON-t is.
        try:
            if raw_path.resolve() != paths.raw.resolve():
                import shutil
                paths.raw.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(raw_path, paths.raw)
        except Exception as e:  # noqa: BLE001 - a masolas hibaja ne allitson le
            logger.warning("A nyers JSON masolasa a kimeneti mappaba nem sikerult: %s", e)
    else:
        from .transcribe import transcribe_audio  # kesleltetett import
        result = transcribe_audio(input_file, cfg, raw_json_path=paths.raw)
        save_raw_json(paths.raw, result)
        logger.info("Nyers WhisperX JSON mentve: %s", paths.raw)
        raw_path = paths.raw

    segments = load_segments_from_whisperx(raw_path)

    # 2) Magyar javitas (csak a szoveg megy az LLM-nek) - vagy kihagyva
    if no_clean:
        logger.info("Javitas kihagyva (--no-clean): a nyers WhisperX szoveg lesz a vegleges.")
        for seg in segments:
            seg.hu_cleaned = seg.hu_raw
    else:
        clean_proc = _make_clean_processor(cfg)
        cleaned = clean_proc.process([s.hu_raw for s in segments])
        for seg, text in zip(segments, cleaned):
            seg.hu_cleaned = text
    save_cleaned_json(paths.cleaned, segments)
    logger.info("Magyar JSON mentve: %s", paths.cleaned)

    # 3) Magyar -> angol forditas (a javitott szovegbol) - csak ha kell
    if need_translation:
        translate_proc = _make_translate_processor(cfg, glossary_path)
        english = translate_proc.process([s.hu_cleaned for s in segments])
        for seg, text in zip(segments, english):
            seg.en = text
        save_translated_json(paths.translated, segments)
        logger.info("Angol forditas JSON mentve: %s", paths.translated)
    else:
        logger.info("Csak magyar kimenet (--lang hu): a forditas kihagyva.")

    return segments


def _export(mode: str, lang: str, paths: OutputPaths, segments: List[Segment],
            base: str, keep_existing_srt: bool = False) -> List[Path]:
    """A --mode es --lang szerinti kimenetek. Vissza: irt fajlok listaja.

    keep_existing_srt=True eseten egy mar letezo SRT-t nem ir felul (pl. ha
    kezzel javitott vegleges felirat van ott) - csak a hianyzo kimeneteket
    (pl. HTML) keszti el."""
    want_hu = lang in ("both", "hu")
    want_en = lang in ("both", "en")

    written: List[Path] = [paths.raw, paths.cleaned]
    if want_en:
        written.append(paths.translated)

    if mode in ("subtitle", "all"):
        if want_hu:
            if keep_existing_srt and paths.srt_hu.exists():
                logger.info("Magyar SRT mar letezik, megtartva: %s", paths.srt_hu)
            else:
                export_srt.write_srt(paths.srt_hu, segments, field="hu_cleaned")
                written.append(paths.srt_hu)
        if want_en:
            if keep_existing_srt and paths.srt_en.exists():
                logger.info("Angol SRT mar letezik, megtartva: %s", paths.srt_en)
            else:
                export_srt.write_srt(paths.srt_en, segments, field="en")
                written.append(paths.srt_en)
        logger.info("SRT export kesz.")

    if mode in ("transcript", "all"):
        if want_hu:
            export_html.write_html(
                paths.html_hu, segments, field="hu_cleaned",
                title=f"{base} - magyar leirat",
            )
            written.append(paths.html_hu)
        if want_en:
            export_html.write_html(
                paths.html_en, segments, field="en",
                title=f"{base} - English transcript",
            )
            written.append(paths.html_en)
        logger.info("HTML export kesz.")

    if mode == "all":
        # Validalt mesteradat-fajl(ok) a keresett nyelv(ek)hez.
        if want_hu:
            save_final_json(paths.final_hu, segments)
            written.append(paths.final_hu)
        if want_en:
            save_final_json(paths.final_en, segments)
            written.append(paths.final_en)
        logger.info("Validalt mesteradat mentve.")

    return written


def run_pipeline(
    input_file: Path,
    base_name: str,
    cfg: Config,
    mode: str,
    from_json: Optional[str],
    export_only: bool,
    reuse_cleaned: bool,
    lang: str,
    no_clean: bool,
    glossary_path: Optional[str],
    keep_existing_srt: bool = False,
) -> List[Path]:
    """A pipeline fo belepesi pontja. Vissza: az elkeszult fajlok listaja."""
    # A kimenet a felvetel neve szerinti almappaba kerul: output/<base_name>/
    output_dir = Path(cfg.output_dir) / base_name
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = OutputPaths.build(output_dir, base_name)

    segments = _produce_segments(
        input_file, cfg, paths, from_json, export_only, reuse_cleaned, lang,
        no_clean, glossary_path,
    )
    written = _export(mode, lang, paths, segments, base_name, keep_existing_srt)

    logger.info("Kesz. %d fajl irva a(z) '%s' mappaba.", len(written), output_dir)
    return written
