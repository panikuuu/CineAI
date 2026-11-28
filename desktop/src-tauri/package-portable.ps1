param([Parameter(Mandatory=$true)][string]$AppExe, [Parameter(Mandatory=$true)][string]$WorkerDirectory,
      [Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference = 'Stop'
$exe = Get-Item -LiteralPath $AppExe
$worker = Get-Item -LiteralPath $WorkerDirectory
if (!(Test-Path -LiteralPath (Join-Path $worker 'CineAI-worker.exe'))) {
    throw "Missing packaged Python worker in $worker"
}
$outputZip = [IO.Path]::GetFullPath($Destination)
Add-Type -AssemblyName System.IO.Compression.FileSystem
$temporaryZip = "$outputZip.$([Guid]::NewGuid().ToString('n')).tmp"
$stream = [IO.File]::Open($temporaryZip, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
try {
    $archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Create)
    try {
        $level = [IO.Compression.CompressionLevel]::Fastest
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $exe.FullName, 'CineAI.exe', $level)
        foreach ($file in Get-ChildItem -LiteralPath $worker -File -Recurse) {
            $relative = $file.FullName.Substring($worker.FullName.Length+1).Replace('\','/')
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file.FullName, "CineAI-worker/$relative", $level)
        }
    } finally { $archive.Dispose() }
} finally { $stream.Dispose() }
Move-Item -LiteralPath $temporaryZip -Destination $outputZip -Force
