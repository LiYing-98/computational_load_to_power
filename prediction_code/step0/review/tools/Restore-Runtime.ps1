[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$Source,
 [Parameter(Mandatory=$true)][string]$Destination,
 [Parameter(Mandatory=$true)][string]$Manifest
)
$ErrorActionPreference = 'Stop'
$origin = (Resolve-Path -LiteralPath $Source).ProviderPath.TrimEnd('\')
$target = [IO.Path]::GetFullPath($Destination).TrimEnd('\')
if (Test-Path -LiteralPath $target) { throw 'Specify a new directory' }
if ($target.StartsWith($origin+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Use separate trees' }
$files = @(Import-Csv -LiteralPath $Manifest -Encoding UTF8)
if ($files.Length -lt 20 -or 'python.exe' -notin $files.path) { throw 'Invalid runtime file list' }
$sha = [Security.Cryptography.SHA256]::Create()
function Get-PhaseZeroFileDigest([string]$Path) {
 $stream = [IO.File]::OpenRead($Path)
 try { return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','').ToLowerInvariant() }
 finally { $stream.Dispose() }
}
foreach ($entry in $files) {
 $part = $entry.path.Replace('/','\')
 if ($part.Contains(':') -or $part.StartsWith('\') -or $part.Split('\') -contains '..') { throw 'Invalid relative name' }
 $a = [IO.Path]::GetFullPath((Join-Path $origin $part))
 $b = [IO.Path]::GetFullPath((Join-Path $target $part))
 if (-not $a.StartsWith($origin+'\',[StringComparison]::OrdinalIgnoreCase) -or -not $b.StartsWith($target+'\',[StringComparison]::OrdinalIgnoreCase)) {throw $part}
 if ((Get-PhaseZeroFileDigest $a) -ne $entry.sha256) { throw "Source mismatch $part" }
 [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($b))
 [IO.File]::Copy($a,$b,$false)
 if ((Get-PhaseZeroFileDigest $b) -ne $entry.sha256) { throw "Target mismatch $part" }
}
$sha.Dispose()
Write-Output "Rebuilt $($files.Length) files"
& (Join-Path $target 'python.exe') -I -B -X utf8 -c "import sys,numpy,pandas,scipy,sklearn,joblib,pyarrow,psutil; print(sys.version.split()[0],numpy.__version__,sklearn.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Runtime check failed' }
