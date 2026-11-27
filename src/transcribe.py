"""WhisperX transzkripcio, szoszintu igazitas es opcionalis pyannote diarizacio.

A WhisperX-et EGYSZER futtatjuk. A nyers, beszelocimkes eredmenyt JSON-ba
mentjuk, es minden tovabbi lepes (LLM, export) ebbol dolgozik.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

from .config import Config


logger = logging.getLogger("subtitle_pipeline")


def _resolve_device(requested: str):
    """auto -> cuda ha elerheto, egyebkent cpu."""
    import torch  # kesleltetett import, hogy a --help gyors legyen

    if requested == "cpu":
        return "cpu"
    if requested == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError(
                "A config 'cuda'-t ker, de a PyTorch nem lat CUDA eszkozt. "
                "Ellenorizd az NVIDIA driver / CUDA-s PyTorch telepitest, vagy "
                "allitsd a device-t 'cpu'-ra."
            )
        return "cuda"
    # auto
    return "cuda" if torch.cuda.is_available() else "cpu"


def _resolve_compute_type(requested: str, device: str) -> str:
    if requested != "auto":
        return requested
    return "float16" if device == "cuda" else "int8"


def transcribe_audio(input_file: Path, cfg: Config, raw_json_path=None) -> dict:
    """Lefuttatja a teljes WhisperX folyamatot es visszaadja az eredmeny dictet.

    Az eredmeny 'segments' listat tartalmaz, elemenkent start/end/text es
    (diarizacio eseten) speaker mezovel; szoszinten 'words' is jelen lehet.

    Ha raw_json_path meg van adva, a diarizacio ELOTT (az igazitas utan)
    kimenti a koztes eredmenyt, hogy egy esetleges diarizacios hiba miatt ne
    vesszen el a koltseges atirat/igazitas munka.
    """
    import whisperx  # kesleltetett import

    device = _resolve_device(cfg.device)
    compute_type = _resolve_compute_type(cfg.compute_type, device)
    logger.info(
        "WhisperX inditasa: modell=%s, nyelv=%s, device=%s, compute_type=%s",
        cfg.whisper_model, cfg.language, device, compute_type,
    )

    # 1) Atirat
    asr_options = {}
    if cfg.initial_prompt:
        asr_options["initial_prompt"] = cfg.initial_prompt
        logger.info("WhisperX initial_prompt hasznalatban (%d karakter).",
                    len(cfg.initial_prompt))
    model = whisperx.load_model(
        cfg.whisper_model, device, compute_type=compute_type, language=cfg.language,
        asr_options=(asr_options or None),
    )
    audio = whisperx.load_audio(str(input_file))
    result = model.transcribe(
        audio, batch_size=cfg.whisper_batch_size, language=cfg.language
    )
    logger.info("Nyers atirat kesz: %d szegmens.", len(result.get("segments", [])))

    # A nagy modellt felszabaditjuk a VRAM-bol az igazitas/diarizacio elott.
    try:
        import gc
        import torch
        del model
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001 - takaritas, nem kritikus
        pass

    # 2) Szoszintu igazitas (magyar)
    try:
        align_model, metadata = whisperx.load_align_model(
            language_code=cfg.language, device=device
        )
        result = whisperx.align(
            result["segments"], align_model, metadata, audio, device,
            return_char_alignments=False,
        )
        logger.info("Szoszintu igazitas kesz.")
        try:
            import gc
            import torch
            del align_model
            gc.collect()
            if device == "cuda":
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "Alignment nem sikerult magyar nyelvnel (%s). Folytatas igazitas "
            "nelkuli idobelyegekkel.", e,
        )

    # Koztes mentes az igazitas utan, diarizacio ELOTT (biztonsagi halo).
    if raw_json_path is not None:
        try:
            from .segments import save_raw_json
            save_raw_json(raw_json_path, result)
            logger.info("Koztes (diarizacio elotti) mentes: %s", raw_json_path)
        except Exception as e:  # noqa: BLE001 - a mentes hibaja ne allitsa le a futast
            logger.warning("Koztes mentes nem sikerult: %s", e)

    # 3) Diarizacio (opcionalis)
    if cfg.enable_diarization:
        hf_token = os.getenv("HF_TOKEN")
        if not hf_token:
            raise RuntimeError(
                "A diarizacio be van kapcsolva, de nincs HF_TOKEN kornyezeti "
                "valtozo. Allitsd be a Hugging Face Read tokent HF_TOKEN neven, "
                "vagy kapcsold ki a diarizaciot (enable_diarization=false)."
            )
        result = _run_diarization(whisperx, audio, result, device, hf_token, cfg)
    else:
        logger.info("Diarizacio kikapcsolva; a szegmensek speaker cimke nelkul maradnak.")

    return result


def _run_diarization(whisperx, audio, result: dict, device: str,
                     hf_token: str, cfg: Config) -> dict:
    """pyannote diarizacio es a beszelok szegmensekhez rendelese.

    A WhisperX API tobb verzioban is elterhet, ezert rugalmasan importalunk.
    """
    logger.info("pyannote diarizacio inditasa...")

    DiarizationPipeline = None
    try:
        # Ujabb whisperx
        from whisperx.diarize import DiarizationPipeline  # type: ignore
    except Exception:  # noqa: BLE001
        DiarizationPipeline = getattr(whisperx, "DiarizationPipeline", None)

    if DiarizationPipeline is None:
        raise RuntimeError(
            "Nem talalhato a WhisperX DiarizationPipeline. Ellenorizd, hogy a "
            "whisperx es a pyannote.audio telepitve van-e a kornyezetben."
        )

    # A WhisperX API verziofuggo: ujabb 'token=', regebbi 'use_auth_token='.
    try:
        diarize_model = DiarizationPipeline(token=hf_token, device=device)
    except TypeError:
        diarize_model = DiarizationPipeline(use_auth_token=hf_token, device=device)

    kwargs = {}
    if cfg.min_speakers is not None:
        kwargs["min_speakers"] = cfg.min_speakers
    if cfg.max_speakers is not None:
        kwargs["max_speakers"] = cfg.max_speakers

    diarize_segments = diarize_model(audio, **kwargs)
    result = whisperx.assign_word_speakers(diarize_segments, result)

    speakers = sorted({
        s.get("speaker") for s in result.get("segments", []) if s.get("speaker")
    })
    logger.info("Diarizacio kesz. Talalt beszelok: %s", speakers or "nincs")
    return result
