param([string]$Python = "$PSScriptRoot\..\..\.venv\Scripts\python.exe")
$ErrorActionPreference = "Stop"
Push-Location "$PSScriptRoot\..\.."
try {
    & $Python -m PyInstaller --noconfirm packaging/windows/CineAI.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
} finally { Pop-Location }
