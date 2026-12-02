# Builds "WSP VO Management System.exe" and (if Inno Setup is installed) the Windows installer.
# Usage:  powershell -ExecutionPolicy Bypass -File build.ps1
#
# Optional code signing (removes the "Windows protected your PC" warning on other PCs):
#   $env:AQUAVO_SIGN_PFX  = "C:\certs\nwsdb-codesign.pfx"   # certificate from a CA or NWSDB IT
#   $env:AQUAVO_SIGN_PASS = "<pfx password>"
# signtool.exe comes with the Windows SDK.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Installing build requirements..." -ForegroundColor Cyan
python -m pip install --quiet -r requirements.txt pyinstaller pillow

Write-Host "Generating icons..." -ForegroundColor Cyan
python tools\make_icon.py

if (Test-Path dist) { Remove-Item -Recurse -Force dist }
Write-Host "Building WSP VO Management System.exe..." -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean AquaVO.spec

function Sign-File($path) {
    if (-not $env:AQUAVO_SIGN_PFX) { return }
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
                Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $signtool) { Write-Host "signtool.exe not found (install the Windows SDK) - skipping signing" -ForegroundColor Yellow; return }
    & $signtool.FullName sign /f $env:AQUAVO_SIGN_PFX /p $env:AQUAVO_SIGN_PASS /fd SHA256 `
        /tr http://timestamp.digicert.com /td SHA256 /d "WSP VO Management System" $path
    Write-Host "Signed $path" -ForegroundColor Green
}
Sign-File "dist\WSP VO Management System\WSP VO Management System.exe"

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    Write-Host "Building installer..." -ForegroundColor Cyan
    & $iscc /Q installer\AquaVO.iss
    Get-ChildItem "Output\WSP VO Management System Setup *.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { Sign-File $_.FullName }
    Write-Host "Installer ready in .\Output" -ForegroundColor Green
} else {
    Write-Host "Inno Setup 6 not found - skipped installer. The app is in 'dist\WSP VO Management System'" -ForegroundColor Yellow
}
