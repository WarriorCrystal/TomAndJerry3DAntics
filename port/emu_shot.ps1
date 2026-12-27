# Starts a file in the portable Azahar, takes pictures of its window, then closes that instance.
#   port\emu_shot.ps1 -File out\TomAndJerry.3dsx -At 8,20
param([Parameter(Mandatory)][string]$File, [int[]]$At = @(10), [string]$OutDir = "$PSScriptRoot\..\build")
$exe = (Get-ChildItem "$PSScriptRoot\..\tools\azahar" -Recurse -Filter azahar.exe | Select-Object -First 1).FullName
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class Win {
    public struct RECT { public int L, T, R, B; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
[void][Win]::SetProcessDPIAware()
$p = Start-Process $exe -ArgumentList ('"{0}"' -f (Resolve-Path $File).Path) -PassThru
$elapsed = 0
foreach ($t in $At) {
    Start-Sleep -Seconds ($t - $elapsed); $elapsed = $t
    $p.Refresh()
    if ($p.HasExited) { "emulator exited ($($p.ExitCode))"; break }
    $r = New-Object Win+RECT
    [void][Win]::GetWindowRect($p.MainWindowHandle, [ref]$r)
    $bmp = New-Object Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $dc = $g.GetHdc(); [void][Win]::PrintWindow($p.MainWindowHandle, $dc, 2); $g.ReleaseHdc($dc)
    $path = Join-Path $OutDir "emu_$t.png"
    $bmp.Save($path); $g.Dispose(); $bmp.Dispose()
    "$path  title: $($p.MainWindowTitle)"
}
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
