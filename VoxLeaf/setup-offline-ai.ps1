. (Join-Path $PSScriptRoot 'windows-python.ps1')
& $python -m pip install -r requirements.txt -r requirements-local-ai.txt
if ($LASTEXITCODE -ne 0) { throw 'AI dependency installation failed.' }
& $python scripts/download-local-models.py
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Rerun to retry.' }
Write-Host 'AI installed. Run .\start-windows.ps1. Install ffmpeg on PATH for MP3 compression.'
