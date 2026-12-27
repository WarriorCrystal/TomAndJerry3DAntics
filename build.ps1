# Builds the port from your own copy of the game. The first run also fetches the tools into .\tools.
#   .\build.ps1 -Rom path\to\game.md          first time
#   .\build.ps1                               again, with the same copy
param([string]$Rom,
      [ValidateSet('all', 'pc', 'cover', '3ds')][string]$Target = 'all')
$ErrorActionPreference = 'Stop'
$copy = Join-Path $PSScriptRoot 'original\game.md'
if ($Rom) {
    $sha1 = (Get-FileHash -Algorithm SHA1 -LiteralPath $Rom).Hash
    if ($sha1 -ne '09DD23AB18DCAF4E21754992A898504188BD76F2') {
        Write-Warning "This is not the tested release (USA, SHA-1 09DD23AB...). Yours is $sha1; it may not work."
    }
    New-Item -ItemType Directory -Force (Split-Path $copy) | Out-Null
    Copy-Item -Force -LiteralPath $Rom $copy
}
if (-not (Test-Path $copy)) { throw 'Give your copy of the game: .\build.ps1 -Rom path\to\game.md' }
if ($PSScriptRoot -match '\s') { throw 'Move this folder to a path without spaces.' }
if (-not (Test-Path "$PSScriptRoot\tools\msys64\opt\devkitpro\libctru\lib\libctru.a")) {
    & "$PSScriptRoot\setup.ps1"
}
$env:MSYSTEM = 'MSYS'; $env:CHERE_INVOKING = '1'
$posix = '/' + $PSScriptRoot.Substring(0, 1).ToLower() + ($PSScriptRoot.Substring(2) -replace '\\', '/')
$ErrorActionPreference = 'Continue'
& "$PSScriptRoot\tools\msys64\usr\bin\bash.exe" -l "$posix/build.sh" $Target
exit $LASTEXITCODE
