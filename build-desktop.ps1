param(
    [string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe",
    [string]$MovieLensArchive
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
    if (!$MovieLensArchive) {
        $MovieLensArchive = Join-Path (Get-Location) 'build/ml-32m.zip'
        if (!(Test-Path -LiteralPath $MovieLensArchive)) {
            New-Item -ItemType Directory -Force build | Out-Null
            $download = "$MovieLensArchive.partial"
            curl.exe --fail --location --retry 3 --output $download 'https://files.grouplens.org/datasets/movielens/ml-32m.zip'
            if ($LASTEXITCODE -ne 0) { throw 'MovieLens 32M download failed' }
            Move-Item -LiteralPath $download -Destination $MovieLensArchive -Force
        }
    }
    Invoke-Checked $Python @("packaging/windows/prepare_release_model.py", $MovieLensArchive, "build/release-model")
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
