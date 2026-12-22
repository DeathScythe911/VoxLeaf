# Run this script from the extracted updated package while the old VoxLeaf server is stopped.
param([string]$Target = 'G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf')
$ErrorActionPreference = 'Stop'
$Source = $PSScriptRoot
$Target = [System.IO.Path]::GetFullPath($Target)
if (([System.IO.Path]::GetFullPath($Source)).TrimEnd('\') -eq $Target.TrimEnd('\')) {
    throw 'This is already the installation folder; no update is necessary.'
}
if (-not (Test-Path (Join-Path $Target 'voxleaf\main.py'))) {
    throw "The target folder does not look like an existing VoxLeaf installation: $Target"
}
$backup = Join-Path $Target ('backup_before_preload_bookmarks_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $backup | Out-Null
foreach ($folder in @('voxleaf','static','data')) {
    if (Test-Path (Join-Path $Target $folder)) { Copy-Item -Path (Join-Path $Target $folder) -Destination (Join-Path $backup $folder) -Recurse -Force }
}
foreach ($folder in @('voxleaf','static','tests','scripts','docs')) {
    $dest = Join-Path $Target $folder
    if (-not (Test-Path $dest)) { New-Item -ItemType Directory -Path $dest | Out-Null }
    Copy-Item -Path (Join-Path (Join-Path $Source $folder) '*') -Destination $dest -Recurse -Force
}
foreach ($file in @('requirements.txt','requirements-dev.txt','requirements-local-ai.txt','.env.example',
                     'README.md','requirements-linux.lock','compose.yaml','Caddyfile','START-HERE.txt','windows-python.ps1','start-windows.ps1','start.sh','setup-offline-ai.ps1','Dockerfile',
                     '.dockerignore','.gitignore','pytest.ini')) {
    Copy-Item (Join-Path $Source $file) -Destination (Join-Path $Target $file) -Force
}
Write-Host "Updated VoxLeaf code at $Target" -ForegroundColor Green
Write-Host "Backed up original application code at $backup"
Write-Host 'Your data, account database, uploads, .env, and .venv were NOT replaced.' -ForegroundColor Green
Write-Host "Next: cd `"$Target`"; .\start-windows.ps1"
