@echo off
REM ============================================================================
REM  Leiratozas inditoja - BARHONNAN futtathato (a projekt venv-jet hasznalja).
REM  Nem kell a projektmappaba allni, es nem kell aktivalni a venv-et.
REM
REM  Peldak (barmelyik mappabol, teljes utvonallal vagy PATH-ra teve):
REM    leiratoz.cmd 13epizod.mp4 --mode all
REM    leiratoz.cmd "D:\videok\ep1.mp4" "D:\videok\ep2.mp4" --mode all
REM    leiratoz.cmd --input-dir "D:\felvetelek" --mode all
REM    leiratoz.cmd                       (a 0_hang mappa teljes tartalma)
REM    leiratoz.cmd "D:\x.mp4" --output-dir "D:\kesz_leiratok"
REM    leiratoz.cmd 13epizod.mp4 --mode all --lang hu
REM ============================================================================
setlocal
"%~dp0.venv\Scripts\python.exe" "%~dp0subtitle_pipeline.py" %*
endlocal
