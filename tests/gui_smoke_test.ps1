# GUI 启动冒烟测试：写入主题偏好 -> 启动(源码或EXE) -> 按标题定位窗口 -> 截图 -> 关闭
param(
    [ValidateSet("light", "dark")][string]$Theme = "light",
    [ValidateSet("zh", "en")][string]$Lang = "zh",
    [string]$Out = "gui_screenshot.png",
    [ValidateSet("source", "exe")][string]$Target = "source",
    [ValidateSet("standard", "pro")][string]$Edition = "standard"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$shot = Join-Path $PSScriptRoot $Out
if ($Edition -eq "pro") {
    $titleZh = "Python 打包 EXE 工具 · 专业版"
    $titleEn = "Python → EXE Packer Pro"
} else {
    $titleZh = "Python 打包 EXE 工具"
    $titleEn = "Python → EXE Packer"
}
$title = if ($Lang -eq "en") { $titleEn } else { $titleZh }

# 写入主题/语言偏好（程序启动时读取）
$dark = if ($Theme -eq "dark") { "true" } else { "false" }
Set-Content -Path (Join-Path $root "packer_config.json") -Value "{`"dark`": $dark, `"lang`": `"$Lang`"}" -Encoding UTF8

if ($Target -eq "exe") {
    $exeName = if ($Edition -eq "pro") { "Python打包EXE工具专业版.exe" } else { "Python打包EXE工具.exe" }
    $exe = Join-Path $root $exeName
    if (-not (Test-Path $exe)) { throw "未找到 $exe" }
    $proc = Start-Process $exe -WorkingDirectory $root -PassThru
} else {
    $py = Join-Path $root "venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { $py = "python" }
    $srcName = if ($Edition -eq "pro") { "exe_packer_pro.py" } else { "exe_packer.py" }
    $proc = Start-Process $py -ArgumentList "`"$root\$srcName`"" -WorkingDirectory $root -PassThru
}

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Cap {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  public struct RECT { public int L, T, R, B; }
}
"@

$win = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 800
    $win = Get-Process | Where-Object { $_.MainWindowTitle -eq $title } | Select-Object -First 1
    if ($win) { break }
}
if (-not $win) {
    Stop-Process -Id $proc.Id -Force -Confirm:$false -ErrorAction SilentlyContinue
    throw "未找到 GUI 主窗口"
}
$hwnd = $win.MainWindowHandle
[Win32Cap]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 700
$r = New-Object Win32Cap+RECT
[Win32Cap]::GetWindowRect($hwnd, [ref]$r) | Out-Null
$w = $r.R - $r.L; $h = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [Win32Cap]::PrintWindow($hwnd, $hdc, 2)
$g.ReleaseHdc($hdc); $g.Dispose()
$bmp.Save($shot, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Stop-Process -Id $win.Id -Force -Confirm:$false -ErrorAction SilentlyContinue
Stop-Process -Id $proc.Id -Force -Confirm:$false -ErrorAction SilentlyContinue
if (-not $ok) { throw "PrintWindow 截图失败" }
Write-Output "[$Target/$Theme] GUI 启动正常，窗口 ${w}x${h}，截图：$shot"