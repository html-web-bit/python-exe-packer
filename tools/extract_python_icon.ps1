# 从本机 python.exe 提取 Python 终端图标并合成多尺寸 ICO（仓库二进制资产再生脚本）
# 用法: pwsh -NoProfile -File tools\extract_python_icon.ps1 [-PythonExe "C:\...\python.exe"]
param([string]$PythonExe = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$assets = Join-Path $root "assets"
New-Item -ItemType Directory -Force $assets | Out-Null

if (-not $PythonExe) {
    $cand = @(
        (Join-Path $root "venv\Scripts\python.exe"),
        "C:\Program Files\Python314\python.exe",
        "C:\Program Files\Python313\python.exe",
        "C:\Program Files\Python312\python.exe"
    )
    $PythonExe = $cand | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $PythonExe) {
        $py = (Get-Command python -ErrorAction SilentlyContinue).Source
        if ($py) { $PythonExe = $py } else { throw "未找到 python.exe，请用 -PythonExe 指定" }
    }
}
Write-Output "图标来源: $PythonExe"

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class IconX {
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern uint PrivateExtractIconsW(string f, int idx, int size, int flags, IntPtr[] icons, uint[] ids, uint n, uint fl);
 [DllImport("user32.dll")] public static extern bool DestroyIcon(IntPtr h);
}
"@
foreach ($s in 16, 24, 32, 48, 64, 128, 256) {
    $h = New-Object IntPtr[] 1; $ids = New-Object uint[] 1
    $n = [IconX]::PrivateExtractIconsW($PythonExe, 0, $s, 0, $h, $ids, 1, 0)
    if ($n -ge 1 -and $h[0] -ne [IntPtr]::Zero) {
        $ico = [System.Drawing.Icon]::FromHandle($h[0])
        $fs = [System.IO.File]::Create((Join-Path $assets "py_$s.ico"))
        $ico.Save($fs); $fs.Close(); $ico.Dispose()
        [IconX]::DestroyIcon($h[0]) | Out-Null
        Write-Output "提取 ${s}px OK"
    }
}

$py = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py -c @"
import sys; sys.path.insert(0, r'$root')
import packer_core as core
from PIL import Image
from pathlib import Path
d = Path(r'$assets')
pngs = []
for s in (16, 24, 32, 48, 64, 128, 256):
    p = d / f'py_{s}.png'
    Image.open(d / f'py_{s}.ico').convert('RGBA').save(p)
    pngs.append(p)
out = core.make_ico(pngs, d / 'python_terminal.ico')
Image.open(d / 'py_256.png').save(d / 'python_terminal_preview.png')
print('合成 ICO:', out, sorted(Image.open(out).info['sizes']))
"@
