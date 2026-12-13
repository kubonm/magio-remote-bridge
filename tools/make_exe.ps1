<#
  Packs a zip of the built app folder into one downloadable exe (see launcher.cs).
  Called by build.ps1; uses the C# compiler that is part of Windows.

    .\tools\make_exe.ps1 -Zip app.zip -Out release\MagioRemoteBridge-1.0.exe
#>
param(
    [Parameter(Mandatory)][string]$Zip,
    [Parameter(Mandatory)][string]$Out
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$init = Get-Content -Raw -Encoding UTF8 "$root\rb\__init__.py"
$version = [regex]::Match($init, 'VERSION = "(.+)"').Groups[1].Value
$copyright = [regex]::Match($init, 'COPYRIGHT = "(.+)"').Groups[1].Value
$version4 = ($version.Split(".") + @("0", "0", "0"))[0..3] -join "."
$hash = (Get-FileHash $Zip -Algorithm SHA256).Hash.Substring(0, 8).ToLower()

$src = Join-Path ([IO.Path]::GetTempPath()) "MagioRemoteBridge-launcher-$PID.cs"
(Get-Content -Raw -Encoding UTF8 "$PSScriptRoot\launcher.cs").
    Replace("@VERSION4@", $version4).Replace("@VERSION@", $version).
    Replace("@COPYRIGHT@", $copyright).Replace("@HASH@", $hash) | Set-Content -Encoding UTF8 $src
try {
    & $csc /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ "/out:$Out" `
        "/win32icon:$root\rb\assets\app.ico" "/win32manifest:$PSScriptRoot\launcher.manifest" `
        "/resource:$Zip,app.zip" /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
        /r:System.Windows.Forms.dll /r:System.Drawing.dll $src
    if ($LASTEXITCODE -ne 0) { throw "csc failed" }
} finally {
    Remove-Item $src
}
