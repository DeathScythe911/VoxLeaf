$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    & py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 from python.org, including the Python launcher.' }
}
# A file avoids Windows PowerShell native argument quote stripping of python -c strings.
& $python (Join-Path $PSScriptRoot 'scripts\python-check.py')
if ($LASTEXITCODE -ne 0) {
    throw 'Unsupported .venv. Rename .venv to .venv-old, then rerun. Do not remove data or .env.'
}
