# Puts every tool this port needs under .\tools. No installers, PATH or registry changes.
param([switch]$Emulator)   # also fetch the Azahar emulator, for testing
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = $PSScriptRoot
$Tools = Join-Path $Root 'tools'
$Dl = Join-Path $Tools 'dl'
New-Item -ItemType Directory -Force $Dl | Out-Null

function Download([string]$Url, [string]$Name) {
    $file = Join-Path $Dl $Name
    if (-not (Test-Path $file)) {
        Write-Host "downloading $Name"
        Invoke-WebRequest -UseBasicParsing $Url -OutFile "$file.part"
        Move-Item -Force "$file.part" $file
    }
    $file
}
function Unzip([string]$Zip, [string]$To) {
    New-Item -ItemType Directory -Force $To | Out-Null
    Expand-Archive -Force -LiteralPath $Zip -DestinationPath $To
}
function Latest([string]$Repo, [string]$Pattern) {
    $r = Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ 'User-Agent' = 'setup-script' }
    $r.assets | Where-Object { $_.name -match $Pattern } | Select-Object -First 1
}

# PC compiler (test harness).
if (-not (Test-Path "$Tools\llvm-mingw")) {
    Unzip (Download 'https://github.com/mstorsjo/llvm-mingw/releases/download/20261202/llvm-mingw-20261202-ucrt-x86_64.zip' 'llvm-mingw.zip') $Tools
    Move-Item "$Tools\llvm-mingw-20261202-ucrt-x86_64" "$Tools\llvm-mingw"
}
# Python (embeddable).
if (-not (Test-Path "$Tools\python\python.exe")) {
    Unzip (Download 'https://www.python.org/ftp/python/3.13.1/python-3.13.1-embed-amd64.zip' 'python.zip') "$Tools\python"
}
# Python libraries, unpacked straight from their wheels: disassembler and image handling.
foreach ($lib in @(@('capstone', 'py3-none-win_amd64'), @('pillow', 'cp313-cp313-win_amd64'))) {
    $name, $tag = $lib
    $folder = if ($name -eq 'pillow') { 'PIL' } else { $name }
    if (Test-Path "$Tools\pylibs\$folder") { continue }
    $info = Invoke-RestMethod "https://pypi.org/pypi/$name/json"
    $wheel = $info.urls | Where-Object { $_.filename -like "*-$tag.whl" } | Select-Object -First 1
    if (-not $wheel) { throw "no $tag wheel for $name" }
    Unzip (Download $wheel.url "$name.zip") "$Tools\pylibs"
}
# .cia packaging.
if (-not (Test-Path "$Tools\makerom.exe")) {
    Unzip (Download 'https://github.com/3DSGuy/Project_CTR/releases/download/makerom-v0.19.0/makerom-v0.19.0-win_x86_64.zip' 'makerom.zip') $Tools
}
if (-not (Test-Path "$Tools\bannertool.exe")) {
    Unzip (Download 'https://github.com/carstene1ns/3ds-bannertool/releases/download/1.2.3/bannertool-1.2.3-windows.zip' 'bannertool.zip') "$Dl\bannertool"
    Get-ChildItem "$Dl\bannertool" -Recurse -Filter bannertool.exe | Copy-Item -Destination $Tools
}
# 3DS emulator for testing, in portable mode (a user\ folder beside the exe).
if ($Emulator -and -not (Test-Path "$Tools\azahar")) {
    $a = Latest 'azahar-emu/azahar' 'windows-msvc.*\.zip$'
    if (-not $a) { $a = Latest 'azahar-emu/azahar' 'windows.*\.zip$' }
    Unzip (Download $a.browser_download_url $a.name) "$Tools\azahar"
    $exe = Get-ChildItem "$Tools\azahar" -Recurse -Filter azahar.exe | Select-Object -First 1
    New-Item -ItemType Directory -Force (Join-Path $exe.DirectoryName 'user') | Out-Null
}
# Emulation core.
if (-not (Test-Path "$Tools\picodrive")) {
    $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    git clone https://github.com/irixxxx/picodrive "$Tools\picodrive"
    git -C "$Tools\picodrive" checkout -q ea492ccde64acd11eb0e492001b9274d4d410d90   # the tested version
    git -C "$Tools\picodrive" submodule update --init --recursive
    if ($LASTEXITCODE) { throw 'could not fetch PicoDrive' }
    $ErrorActionPreference = $eap
}
# devkitARM through a private MSYS2.
$msys = "$Tools\msys64"
function Bash([string]$Command, [switch]$MayFail) {
    $env:MSYSTEM = 'MSYS'; $env:CHERE_INVOKING = '1'
    $sh = Join-Path $Dl 'step.sh'
    [IO.File]::WriteAllText($sh, "set -e`n$Command`n")
    $posix = '/' + $sh.Substring(0, 1).ToLower() + ($sh.Substring(2) -replace '\\', '/')
    $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & "$msys\usr\bin\bash.exe" -l $posix
    $code = $LASTEXITCODE; $ErrorActionPreference = $eap
    if ($code -ne 0 -and -not $MayFail) { throw "msys step failed ($code)" }
}
if (-not (Test-Path "$msys\opt\devkitpro\libctru\lib\libctru.a")) {
    if (-not (Test-Path "$msys\usr\bin\bash.exe")) {
        $sfx = Download 'https://github.com/msys2/msys2-installer/releases/download/nightly-x86_64/msys2-base-x86_64-latest.sfx.exe' 'msys2-base.sfx.exe'
        & $sfx -y "-o$Tools\" | Out-Null
        Bash 'pacman -Syuu --noconfirm' -MayFail
        Bash 'pacman -Syuu --noconfirm'
    }
    Bash (@(
        'grep -q "^\[dkp-libs\]" /etc/pacman.conf || {',
        '  pacman-key --recv BC26F752D25B92CE272E0F44F7FD5492264BB9D0 --keyserver keyserver.ubuntu.com &&',
        '  pacman-key --lsign BC26F752D25B92CE272E0F44F7FD5492264BB9D0 &&',
        '  pacman -U --noconfirm https://pkg.devkitpro.org/devkitpro-keyring.pkg.tar.zst &&',
        '  printf "\n[dkp-libs]\nServer = https://pkg.devkitpro.org/packages\n\n[dkp-windows]\nServer = https://pkg.devkitpro.org/packages/windows/\$arch/\n" >> /etc/pacman.conf; }',
        'pacman -Sy --noconfirm',
        'pacman -S --noconfirm --needed make git devkitARM devkitarm-rules libctru citro3d citro2d 3dstools general-tools picasso 3ds-zlib 3ds-libpng'
    ) -join "`n")
}
Write-Host 'SETUP DONE'
