. (Join-Path $PSScriptRoot 'windows-python.ps1')
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $python -m uvicorn voxleaf.main:app --host 127.0.0.1 --port 8000
