@echo off
REM ============================================================================
REM  HELYI leiratozas - a helyi Ollama modelleket hasznalja (config.local.json).
REM  Nem kell internet/kulcs; a javitas qwen2.5:14b, a forditas qwen3:8b.
REM  Barhonnan futtathato, minden extra parametert tovabbad.
REM
REM  Peldak:
REM    leiratoz-helyi.cmd --mode all --lang hu          (a 0_hang mappa)
REM    leiratoz-helyi.cmd "D:\x.mp4" --mode all
REM    leiratoz-helyi.cmd 0_hang\13_eps.mp4 --from-json output\13_eps\13_eps_whisperx_raw.json
REM ============================================================================
setlocal
"%~dp0.venv\Scripts\python.exe" "%~dp0subtitle_pipeline.py" --config "%~dp0config.local.json" %*
endlocal
