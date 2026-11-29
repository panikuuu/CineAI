param(
    [string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program failed with exit code $LASTEXITCODE"
    }
}

Push-Location $PSScriptRoot
try {
    Invoke-Checked $Python @("-m", "PyInstaller", "--noconfirm", "packaging/windows/CineAI-worker.spec")
    Push-Location desktop
    try {
        Invoke-Checked "npm.cmd" @("ci", "--no-audit", "--no-fund")
        Invoke-Checked "npm.cmd" @("test")
        Invoke-Checked "npm.cmd" @("run", "tauri", "--", "build", "--config", "src-tauri/release.conf.json")
    } finally {
        Pop-Location
    }
} finally {
    Pop-Location
}
