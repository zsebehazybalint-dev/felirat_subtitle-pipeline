"""Konfiguracio betoltese es alapertelmezett ertekek.

A konfiguracio egy opcionalis config.json-bol jon; ha nincs, minden ertek
alapertelmezett. A parancssori kapcsolok felulirjak a config.json ertekeit.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


# --- Alapertelmezett ertekek (config.json es CLI felulirhatja) ---
DEFAULTS = {
    # WhisperX / transzkripcio
    "whisper_model": "large-v2",       # pl. "large-v2", "large-v3"
    "language": "hu",                   # magyar bemenet
    "initial_prompt": "",              # opcionalis tema-szotar a WhisperX-nek
                                        #  (kulcsszavak/nevek helyes alakja a jobb atirasert)
    "device": "auto",                   # "auto" | "cuda" | "cpu"
    "compute_type": "auto",             # "auto" | "float16" | "int8" | "float32"
    "whisper_batch_size": 8,            # WhisperX belso batch (nem az LLM batch)
    "enable_diarization": True,         # pyannote beszelo-szetvalasztas
    "min_speakers": None,               # opcionalis diarizacios hint
    "max_speakers": None,               # opcionalis diarizacios hint

    # LLM backend valasztas:
    #   "ollama" (helyi, alap) VAGY "openai" (OpenAI-kompatibilis felhos API,
    #   pl. Gemini, Groq, OpenRouter). Az "openai" eseten a kulcs KORNYEZETI
    #   valtozobol jon (api_key_env), soha nem a configbol.
    "llm_provider": "ollama",           # "ollama" | "openai"
    "openai_base_url": "",              # pl. Gemini: https://generativelanguage.googleapis.com/v1beta/openai
    "api_key_env": "GEMINI_API_KEY",   # a kulcsot tartalmazo kornyezeti valtozo NEVE

    # Ollama / LLM
    "clean_model": "qwen3:8b",          # magyar javito modell (openai eseten pl. gemini-2.5-flash)
    "translate_model": "qwen3:8b",      # magyar -> angol fordito modell
    "ollama_host": "http://localhost:11434",
    "llm_batch_size": 14,               # 12-16 ajanlott kezdoertek
    "num_ctx": 8192,                    # csak Ollama
    "temperature": 0,
    "disable_thinking": True,           # csak Ollama (qwen3 <think> blokk)
    "llm_timeout": 600,                 # egy LLM hivas idokorlatja (mp)

    # Kimenet
    "output_dir": "output",
    "logs_dir": "logs",
}


@dataclass
class Config:
    whisper_model: str = DEFAULTS["whisper_model"]
    language: str = DEFAULTS["language"]
    initial_prompt: str = DEFAULTS["initial_prompt"]
    device: str = DEFAULTS["device"]
    compute_type: str = DEFAULTS["compute_type"]
    whisper_batch_size: int = DEFAULTS["whisper_batch_size"]
    enable_diarization: bool = DEFAULTS["enable_diarization"]
    min_speakers: Optional[int] = DEFAULTS["min_speakers"]
    max_speakers: Optional[int] = DEFAULTS["max_speakers"]

    llm_provider: str = DEFAULTS["llm_provider"]
    openai_base_url: str = DEFAULTS["openai_base_url"]
    api_key_env: str = DEFAULTS["api_key_env"]

    clean_model: str = DEFAULTS["clean_model"]
    translate_model: str = DEFAULTS["translate_model"]
    ollama_host: str = DEFAULTS["ollama_host"]
    llm_batch_size: int = DEFAULTS["llm_batch_size"]
    num_ctx: int = DEFAULTS["num_ctx"]
    temperature: float = DEFAULTS["temperature"]
    disable_thinking: bool = DEFAULTS["disable_thinking"]
    llm_timeout: int = DEFAULTS["llm_timeout"]

    output_dir: str = DEFAULTS["output_dir"]
    logs_dir: str = DEFAULTS["logs_dir"]

    @classmethod
    def load(cls, config_path: Optional[str]) -> "Config":
        """Betolti a config.json-t, ha van; egyebkent alapertelmezett."""
        data = dict(DEFAULTS)
        if config_path:
            p = Path(config_path)
            if not p.exists():
                raise FileNotFoundError(
                    f"A megadott config fajl nem talalhato: {p}"
                )
            with p.open("r", encoding="utf-8") as f:
                user = json.load(f)
            # Csak ismert kulcsokat fogadunk el, hogy elgepeles ne csusszon at.
            unknown = set(user) - set(DEFAULTS)
            if unknown:
                raise ValueError(
                    f"Ismeretlen kulcs(ok) a config fajlban: {sorted(unknown)}"
                )
            data.update(user)
        return cls(**data)

    def as_dict(self) -> dict:
        return asdict(self)
