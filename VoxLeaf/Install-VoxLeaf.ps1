param([switch]$SkipAI)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'windows-python.ps1')
& $python -m pip install -r requirements-desktop.txt
if ($LASTEXITCODE -ne 0) { throw 'Desktop setup failed. Check the pip output above.' }
if (-not $SkipAI) {
    & $python -m pip install -r requirements-desktop-ai.txt
    if ($LASTEXITCODE -ne 0) { throw 'Speech dependency setup failed. Rerun to retry.' }
    $env:DATA_DIR = & $python -m voxleaf.desktop --print-data-dir
    if ($LASTEXITCODE -ne 0) { throw 'Could not resolve the desktop data folder.' }
    $env:APP_ENV = 'desktop'
    & $python scripts/download-local-models.py
    if ($LASTEXITCODE -ne 0) { throw 'Speech model download failed. Rerun to retry.' }
}
$menu = [Environment]::GetFolderPath('Programs')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $menu 'VoxLeaf.lnk'))
$link.TargetPath = Join-Path (Split-Path $python) 'pythonw.exe'
$link.Arguments = '-m voxleaf.desktop'
$link.WorkingDirectory = $PSScriptRoot
$link.Save()
Write-Host 'Installed. Open VoxLeaf from the Start menu.'
