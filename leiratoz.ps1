# ============================================================================
#  Leiratozas inditoja PowerShell-hez - BARHONNAN futtathato.
#  A projekt venv Python-jat hasznalja; nem kell aktivalni a venv-et.
#
#  Peldak:
#    C:\felirat_subtitle-pipeline\leiratoz.ps1 13epizod.mp4 --mode all
#    C:\felirat_subtitle-pipeline\leiratoz.ps1 "D:\x.mp4" --output-dir "D:\kesz"
#    C:\felirat_subtitle-pipeline\leiratoz.ps1                 # a 0_hang mappa
# ============================================================================
& "$PSScriptRoot\.venv\Scripts\python.exe" "$PSScriptRoot\subtitle_pipeline.py" @args
exit $LASTEXITCODE
