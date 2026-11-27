"""Ollama-alapu LLM hivasok, szigoru valasz-parszolassal es validalassal.

Kozponti elv:
- Az LLM csak feliratszoveget kap, sorszamozott '[n] szoveg' formaban.
- A valaszt szigoruan parszoljuk: minden indexnek pontosan egyszer, nem
  ures szoveggel kell megjelennie, helyes sorrendben.
- Hibas valasznal egyszer ujraprobalunk KISEBB batch-merettel (felezes).
- Ha ez sem sikerul, kivetelt dobunk -> a pipeline megall, nem ir hibas
  vegterméket.
"""

from __future__ import annotations

import logging
import re
from typing import Callable, List

import requests


logger = logging.getLogger("subtitle_pipeline")


class LLMError(RuntimeError):
    """LLM hivas vagy valasz-validalas veglegesen sikertelen."""


# <think>...</think> blokk eltavolitasa (pl. qwen3 gondolkodo mod).
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
# Egy blokk kezdete: soreleji [n]
_INDEX_LINE_RE = re.compile(r"^\s*\[(\d+)\]\s?(.*)$")


def _strip_think(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def _call_ollama(
    host: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    num_ctx: int,
    temperature: float,
    disable_thinking: bool,
    timeout: int,
) -> str:
    """Egyetlen Ollama /api/generate hivas, stream nelkul."""
    url = host.rstrip("/") + "/api/generate"
    options = {"temperature": temperature, "num_ctx": num_ctx}
    payload = {
        "model": model,
        "system": system_prompt,
        "prompt": user_prompt,
        "stream": False,
        "options": options,
    }
    # A 'think' mezot csak akkor kuldjuk, ha keszakarva ki akarjuk kapcsolni.
    # Nem gondolkodo modellek figyelmen kivul hagyjak / hibat adhatnak, ezert
    # a valaszban is levagjuk a <think> blokkot vedelemkent.
    if disable_thinking:
        payload["think"] = False

    try:
        resp = requests.post(url, json=payload, timeout=timeout)
    except requests.exceptions.ConnectionError as e:
        raise LLMError(
            f"Nem sikerult csatlakozni az Ollamahoz ({url}). "
            f"Fut az Ollama? Probald: 'ollama list'. Reszlet: {e}"
        ) from e
    except requests.exceptions.Timeout as e:
        raise LLMError(
            f"Az Ollama hivas idotullepes miatt megszakadt ({timeout} mp)."
        ) from e

    if resp.status_code != 200:
        # A 'think' mezo nem tamogatott modellnel ujraprobalunk nelkule.
        if disable_thinking and "think" in (resp.text or "").lower():
            logger.debug("A modell nem tamogatja a 'think' mezot, ujraprobalas nelkule.")
            payload.pop("think", None)
            resp = requests.post(url, json=payload, timeout=timeout)
        if resp.status_code != 200:
            raise LLMError(
                f"Ollama hiba ({resp.status_code}) a(z) '{model}' modellnel: "
                f"{resp.text[:500]}"
            )

    data = resp.json()
    return _strip_think(data.get("response", ""))


def _call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    timeout: int,
) -> str:
    """Egyetlen hivas OpenAI-kompatibilis chat API-hoz (pl. Gemini, Groq).

    A base_url a '/chat/completions' vegpont GYOKERE, pl. Gemini eseten:
    https://generativelanguage.googleapis.com/v1beta/openai
    429/5xx eseten par alkalommal ujraprobal rovid varakozassal (rate limit).
    """
    import time

    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    last_err = ""
    for attempt in range(4):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        except requests.exceptions.ConnectionError as e:
            raise LLMError(
                f"Nem sikerult csatlakozni a felhos LLM API-hoz ({url}). "
                f"Ellenorizd az internetet es a base_url-t. Reszlet: {e}"
            ) from e
        except requests.exceptions.Timeout as e:
            raise LLMError(
                f"A felhos LLM hivas idotullepes miatt megszakadt ({timeout} mp)."
            ) from e

        if resp.status_code == 200:
            data = resp.json()
            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as e:
                raise LLMError(f"Varatlan API-valasz szerkezet: {str(data)[:300]}") from e
            return _strip_think(content or "")

        # Rate limit / atmeneti szerverhiba -> ujraprobalas backoff-fal.
        if resp.status_code in (429, 500, 502, 503, 504):
            last_err = f"{resp.status_code}: {resp.text[:200]}"
            wait = 2 * (attempt + 1)
            logger.warning("Felhos API atmeneti hiba (%s), ujraprobalas %d mp mulva...",
                           resp.status_code, wait)
            time.sleep(wait)
            continue

        if resp.status_code in (401, 403):
            raise LLMError(
                f"Hitelesitesi hiba ({resp.status_code}) a felhos LLM API-nal. "
                "Ervenyes az API-kulcs a kornyezeti valtozoban? Reszlet: "
                f"{resp.text[:200]}"
            )
        raise LLMError(
            f"Felhos LLM API hiba ({resp.status_code}) a(z) '{model}' modellnel: "
            f"{resp.text[:300]}"
        )

    raise LLMError(f"A felhos LLM API tobbszori probalkozas utan sem valaszolt. {last_err}")


def _parse_indexed_response(response: str, expected: int) -> List[str]:
    """A '[n] szoveg' formatumu valasz parszolasa es validalasa.

    Tobb soros blokkot is kezel: egy blokk a kovetkezo [n]-ig tart.
    Kivetelt dob, ha barmi nem stimmel.
    """
    lines = response.splitlines()
    parsed: dict[int, List[str]] = {}
    current: int | None = None

    for line in lines:
        m = _INDEX_LINE_RE.match(line)
        if m:
            current = int(m.group(1))
            if current in parsed:
                raise LLMError(f"Duplikalt index a valaszban: [{current}]")
            parsed[current] = [m.group(2)]
        elif current is not None:
            # A blokk szovegenek folytatasa (tobbsoros).
            parsed[current].append(line)

    if not parsed:
        raise LLMError(
            "A valasz nem tartalmazott egyetlen '[n] ...' blokkot sem."
        )

    got = sorted(parsed.keys())
    want = list(range(1, expected + 1))
    if got != want:
        missing = sorted(set(want) - set(got))
        extra = sorted(set(got) - set(want))
        raise LLMError(
            f"Rossz indexkeszlet. Vart: 1..{expected}. "
            f"Hianyzo: {missing or 'nincs'}, tobblet: {extra or 'nincs'}."
        )

    result: List[str] = []
    for i in want:
        text = "\n".join(parsed[i]).strip()
        if not text:
            raise LLMError(f"Ures eredmeny a(z) [{i}] indexnel.")
        result.append(text)
    return result


class LLMProcessor:
    """Egy LLM lepes (javitas VAGY forditas) futtatoja batch-ekben."""

    def __init__(
        self,
        host: str,
        model: str,
        system_prompt: str,
        build_user_prompt: Callable[[List[str]], str],
        batch_size: int,
        num_ctx: int,
        temperature: float,
        disable_thinking: bool,
        timeout: int,
        label: str,
        provider: str = "ollama",
        openai_base_url: str = "",
        api_key: str = "",
    ):
        self.host = host
        self.model = model
        self.system_prompt = system_prompt
        self.build_user_prompt = build_user_prompt
        self.batch_size = max(1, batch_size)
        self.num_ctx = num_ctx
        self.temperature = temperature
        self.disable_thinking = disable_thinking
        self.timeout = timeout
        self.label = label  # naplozashoz, pl. "javitas" / "forditas"
        self.provider = provider
        self.openai_base_url = openai_base_url
        self.api_key = api_key

    def _call(self, user_prompt: str) -> str:
        """Egyetlen LLM hivas a beallitott backendhez (ollama / openai)."""
        if self.provider == "openai":
            return _call_openai_compatible(
                base_url=self.openai_base_url,
                api_key=self.api_key,
                model=self.model,
                system_prompt=self.system_prompt,
                user_prompt=user_prompt,
                temperature=self.temperature,
                timeout=self.timeout,
            )
        return _call_ollama(
            host=self.host,
            model=self.model,
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            num_ctx=self.num_ctx,
            temperature=self.temperature,
            disable_thinking=self.disable_thinking,
            timeout=self.timeout,
        )

    def _run_one_batch(self, texts: List[str], allow_split: bool) -> List[str]:
        """Egy batch feldolgozasa; hibanal egyszer felezve ujraprobal."""
        n = len(texts)
        try:
            response = self._call(self.build_user_prompt(texts))
            return _parse_indexed_response(response, n)
        except LLMError as e:
            if not allow_split or n <= 1:
                raise LLMError(
                    f"[{self.label}] Sikertelen batch ({n} blokk), tovabbi "
                    f"felezes nem lehetseges. Hiba: {e}"
                ) from e
            logger.warning(
                "[%s] Hibas valasz %d blokknal, ujraprobalas kisebb batch-merettel. (%s)",
                self.label, n, e,
            )
            # Rekurziv felezes egeszen 1 blokkig: a hibas batch feldarabolodik,
            # amig le nem fut. Csak egy tenylegesen hibas EGYEDI blokk allitja le.
            mid = n // 2
            left = self._run_one_batch(texts[:mid], allow_split=True)
            right = self._run_one_batch(texts[mid:], allow_split=True)
            return left + right

    def process(self, texts: List[str]) -> List[str]:
        """Az osszes szoveg feldolgozasa batch-ekben, sorrendtartoan."""
        results: List[str] = []
        total = len(texts)
        logger.info(
            "[%s] %d feliratblokk feldolgozasa '%s' modellel, batch=%d",
            self.label, total, self.model, self.batch_size,
        )
        for start in range(0, total, self.batch_size):
            chunk = texts[start:start + self.batch_size]
            logger.info(
                "[%s] Batch %d-%d / %d",
                self.label, start + 1, start + len(chunk), total,
            )
            out = self._run_one_batch(chunk, allow_split=True)
            if len(out) != len(chunk):
                raise LLMError(
                    f"[{self.label}] A visszakapott elemek szama ({len(out)}) "
                    f"nem egyezik a bemenettel ({len(chunk)})."
                )
            results.extend(out)

        if len(results) != total:
            raise LLMError(
                f"[{self.label}] Vegso elemszam-eltres: {len(results)} != {total}."
            )
        return results
