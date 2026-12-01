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

The entry point re-executes itself with the `.venv` interpreter, so the virtualenv does not need activating.

## Usage

Outputs are named after the input file's stem and written to their own subfolder: `recording.mp4` gives `output/recording/recording_hu.srt`, `recording_en.srt`, `recording_hu_transcript.html`, and so on.

`--mode` chooses what gets exported (file counts below assume the default `--lang both`):

| Mode | Output |
|---|---|
| `--mode subtitle` | 3 JSON + Hungarian and English SRT (5 files) |
| `--mode transcript` | 3 JSON + Hungarian and English HTML (5 files) |
| `--mode all` | both SRT, both HTML, plus two validated `*_final.json` (9 files) |

`--lang` chooses the languages: `both` (default), `hu` — Hungarian only, the translation pass does not run — or `en`.

### Choosing inputs

```bash
python subtitle_pipeline.py ep1.mp4 ep2.mp4 ep3.mp4 --mode all      # several files in sequence
python subtitle_pipeline.py --input-dir "D:\recordings" --mode all  # every media file in a folder
python subtitle_pipeline.py --mode all                              # every media file in 0_hang/
python subtitle_pipeline.py ep1.mp4 --output-dir "D:\done"          # write results elsewhere
```

`0_hang/` is the drop folder used when no input is given; create it first, as its contents are gitignored. In a batch, one file failing does not stop the others — the run ends with a summary of what succeeded and what did not.

### Re-running without redoing work

Every stage writes its JSON, so a failed or interrupted run can continue from the last good point instead of starting over.

```bash
# reuse an existing WhisperX transcript: no transcription, but the LLM passes run
python subtitle_pipeline.py ep1.mp4 --mode all --from-json output/ep1/ep1_whisperx_raw.json

# continue from the finished Hungarian correction: translation and export only
python subtitle_pipeline.py ep1.mp4 --mode all --reuse-cleaned

# re-export from the existing cleaned/translated JSON: no transcription, no LLM
python subtitle_pipeline.py ep1.mp4 --mode all --export-only

# accept the raw WhisperX text, no correction pass (with --lang hu, no LLM runs at all)
python subtitle_pipeline.py ep1.mp4 --mode all --lang hu --no-clean

# skip files that already have an SRT or HTML, so a 0_hang batch can be re-run
python subtitle_pipeline.py --mode all --skip-existing

# keep an existing, hand-corrected SRT; other outputs are still written
python subtitle_pipeline.py ep1.mp4 --mode all --keep-existing-srt
```

`--from-json` accepts a single input file only. `--keep-existing-srt` protects the SRT file but does not skip the transcription and LLM passes, since the HTML transcript needs them.

### Glossary

```bash
cp glossary.example.txt glossary.txt
python subtitle_pipeline.py ep1.mp4 --mode all --glossary glossary.txt
```

One `hungarian term = english term` per line. It is added to the translation prompt only, never the correction prompt. Without it the run proceeds unchanged.

### Switching model backend

`--config` selects a different preset instead of editing `config.json`. Two are included:

```bash
python subtitle_pipeline.py --mode all --config config.local.json   # local Ollama, no key needed
python subtitle_pipeline.py --mode all --config config.gemini.json  # Gemini, needs GEMINI_API_KEY
```

Windows has three wrappers that use the project's `.venv` and run from any directory, each pinned to one config — `leiratoz.cmd` (and `leiratoz.ps1`) for `config.json`, `leiratoz-helyi.cmd` for the local preset, `leiratoz-gemini.cmd` for Gemini. They forward every other argument:

```
C:\felirat_subtitle-pipeline\leiratoz-helyi.cmd --mode all --lang hu
C:\felirat_subtitle-pipeline\leiratoz.cmd "D:\videos\ep.mp4" --output-dir "D:\done"
```

## Scope

A single-purpose tool for one person's recordings: a CLI, with no web interface, no API and no test suite. It assumes Hungarian input and a machine with an NVIDIA GPU. It is finished in the sense that it does the job it was written for, and it is still in use.
