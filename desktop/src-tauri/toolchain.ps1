# Dot-source before invoking npm run tauri when using the workspace-local toolchain.
$toolchainDir = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../build/toolchain'))
if (Test-Path (Join-Path $toolchainDir 'cargo/bin/cargo.exe')) {
    $env:CARGO_HOME = Join-Path $toolchainDir cargo
    $env:RUSTUP_HOME = Join-Path $toolchainDir rustup
    $env:Path = (Join-Path $env:CARGO_HOME bin) + ';' + $env:Path
}
$msvcSetup = Join-Path $toolchainDir 'msvc/setup_x64.bat'
if (Test-Path $msvcSetup) {
    $buildVars = 'Path','LIB','INCLUDE','VCToolsVersion','VCToolsInstallDir','WindowsSdkBinPath','WindowsSDKVersion','VSCMD_ARG_HOST_ARCH','VSCMD_ARG_TGT_ARCH'
    & cmd.exe /d /c "call `"$msvcSetup`" && set" | ForEach-Object {
        $name, $value = $_ -split '=', 2
        if ($name -in $buildVars) { [Environment]::SetEnvironmentVariable($name, $value, 'Process') }
    }
    $env:WindowsSdkDir = (Join-Path $toolchainDir 'msvc/Windows Kits/10') + '\'
}
if (-not $env:CARGO_TARGET_DIR) {
    $env:CARGO_TARGET_DIR = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../build/tauri-target'))
}
