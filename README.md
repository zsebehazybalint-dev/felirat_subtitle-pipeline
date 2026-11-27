# Hungarian subtitle and transcript pipeline

A command-line tool that turns Hungarian video or audio recordings into timed Hungarian and English subtitles and a speaker-labelled transcript.

## What it does

It transcribes a recording with WhisperX, aligns it at word level, and separates the speakers with pyannote. The transcript then goes through two LLM passes: a conservative correction of speech-recognition errors in the Hungarian text, and a Hungarian-to-English translation. Each run writes `.srt` subtitles for both languages, a standalone HTML transcript with speaker labels and timestamps, and the intermediate JSON from every stage.

The source material, the prompts and the code comments are Hungarian, because the tool was written for Hungarian recordings. This README is in English for readers who do not speak it.

## How it's built

Python 3.12, standard library plus `requests`; no application framework.

- **Transcription and diarization** — `whisperx` (>=3.1.1), which brings in faster-whisper, pyannote.audio, ctranslate2 and torch. Needs the `ffmpeg` CLI on PATH and a Hugging Face read token in `HF_TOKEN`.
- **LLM steps** — either a local Ollama server via `/api/generate` (default model `qwen3:8b`), or any OpenAI-compatible chat API via `/chat/completions`; `config.gemini.json` points at Gemini. The API key is read from an environment variable named in the config, never stored in the config itself.
- `scipy` and `scikit-learn` are pinned to older releases because Windows Smart App Control blocks the native DLLs in newer ones.

The model only ever receives numbered subtitle text — never timecodes or speaker labels — and has to return every index exactly once as `[n] text`. A reply that fails that check is retried with the batch split in half, down to single blocks; if a single block still fails, the run stops instead of writing a damaged subtitle file. Transcription output is saved before diarization starts, so a diarization failure does not cost the GPU work already done.

There is no deployment config and no hosted instance. It runs on one machine, against a local GPU and a local or remote model API.

## Running it locally

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows, torch then has to be reinstalled from the CUDA 12.8 index; on Linux the PyPI wheel is already a cu128 build. The comments in `requirements.txt` give the exact command, and `TELEPITES.md` (Windows) and `TELEPITES_UBUNTU.md` (WSL2/Ubuntu) cover the GPU setup in detail — both in Hungarian.

```bash
export HF_TOKEN=hf_...              # for pyannote diarization
ollama pull qwen3:8b                # or set "llm_provider": "openai" in the config
cp config.example.json config.json

python subtitle_pipeline.py recording.mp4 --mode all
```

The entry point re-executes itself with the `.venv` interpreter, so the virtualenv does not need activating. `--mode` selects `subtitle`, `transcript` or `all`; `--lang` limits output to `hu` or `en`. Passing no arguments processes every media file in `0_hang/` — create that folder first, its contents are gitignored. `--from-json`, `--reuse-cleaned` and `--export-only` re-run the later stages without redoing transcription, and `--skip-existing` makes a batch run resumable.

## Scope

A single-purpose tool for one person's recordings: a CLI, with no web interface, no API and no test suite. It assumes Hungarian input and a machine with an NVIDIA GPU. It is finished in the sense that it does the job it was written for, and it is still in use.
