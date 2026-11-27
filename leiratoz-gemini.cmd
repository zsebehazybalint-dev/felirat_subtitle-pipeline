@echo off
REM ============================================================================
REM  GEMINI leiratozas - a javitas/forditas a felhos Gemini API-n fut
REM  (config.gemini.json). A hang helyben marad (WhisperX), csak a szoveg megy ki.
REM  Elofeltetel: a GEMINI_API_KEY kornyezeti valtozo be van allitva.
REM  Barhonnan futtathato, minden extra parametert tovabbad.
REM
REM  Peldak:
REM    leiratoz-gemini.cmd --mode all --lang hu          (a 0_hang mappa)
REM    leiratoz-gemini.cmd "D:\x.mp4" --mode all
REM    leiratoz-gemini.cmd 0_hang\13_eps.mp4 --from-json output\13_eps\13_eps_whisperx_raw.json
REM ============================================================================
setlocal
"%~dp0.venv\Scripts\python.exe" "%~dp0subtitle_pipeline.py" --config "%~dp0config.gemini.json" %*
endlocal
