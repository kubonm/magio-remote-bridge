<#
  Builds dist\MagioRemoteBridge\MagioRemoteBridge.exe and release\MagioRemoteBridge-<version>.exe

    .\build.ps1                 # build
    .\build.ps1 -Python py      # use another Python (3.11+)

  The virtual environment and PyInstaller work files go to %LOCALAPPDATA% so the
  project can live on a network drive.
#>
param(
    [string]$Python = "python",
    [string]$WorkDir = "$env:LOCALAPPDATA\MagioRemoteBridge-build"
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$venv = Join-Path $WorkDir "venv"
$py = Join-Path $venv "Scripts\python.exe"

$version = (Select-String -Path "$root\rb\__init__.py" -Pattern 'VERSION = "(.+)"').Matches[0].Groups[1].Value
$copyright = (Select-String -Path "$root\rb\__init__.py" -Pattern 'COPYRIGHT = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Magio Remote Bridge $version"

if (-not (Test-Path $py)) {
    Write-Host "Creating virtual environment in $venv"
    & $Python -m venv $venv
}
& $py -m pip install --upgrade pip -q
& $py -m pip install -q -r "$root\requirements.txt" pyinstaller

# Windows version resource
$parts = ($version.Split(".") + @("0", "0", "0"))[0..3] -join ", "
$verFile = Join-Path $WorkDir "version_info.txt"
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($parts), prodvers=($parts), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'kjubounmedia'),
      StringStruct('FileDescription', 'Magio Remote Bridge'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', 'MagioRemoteBridge'),
      StringStruct('LegalCopyright', '$copyright'),
      StringStruct('OriginalFilename', 'MagioRemoteBridge.exe'),
      StringStruct('ProductName', 'Magio Remote Bridge'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Encoding UTF8 $verFile

$dist = Join-Path $WorkDir "dist"
& $py -m PyInstaller --noconfirm --clean --windowed `
    --name MagioRemoteBridge `
    --icon "$root\rb\assets\app.ico" `
    --version-file $verFile `
    --add-data "$root\rb\assets;rb\assets" `
    --collect-data sv_ttk `
    --collect-all winrt `
    --collect-submodules pycaw --collect-submodules comtypes `
    --hidden-import speech_recognition `
    --distpath $dist --workpath (Join-Path $WorkDir "build") --specpath $WorkDir `
    "$root\main.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# pack it into one exe in release\ next to the sources
New-Item -ItemType Directory -Force (Join-Path $root "release") | Out-Null
$zip = Join-Path $WorkDir "app.zip"
$exe = Join-Path $root "release\MagioRemoteBridge-$version.exe"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path (Join-Path $dist "MagioRemoteBridge") -DestinationPath $zip
& "$root\tools\make_exe.ps1" -Zip $zip -Out $exe
Write-Host "Done: $dist\MagioRemoteBridge\MagioRemoteBridge.exe"
Write-Host "      $exe"
