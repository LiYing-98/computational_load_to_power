[CmdletBinding()]
param(
    [string] $Kit = $env:EXR_PACKAGE,
    [string] $Project,
    [string] $Exp,
    [string] $Fixed,
    [string] $Alternate,
    [string] $Python,
    [string] $Dest,
    [switch] $SkipRaw,
    [switch] $SkipBrowser,
    [switch] $PlanOnly
)
$ErrorActionPreference = 'Stop'
$Stage = Split-Path -Parent $PSScriptRoot
if (-not $Kit) { throw '请用 -Kit 指向专项修订执行包 ZIP 或解压目录。' }
$Kit = (Resolve-Path -LiteralPath $Kit).Path
if (-not $Project) { $Project = (Resolve-Path -LiteralPath (Join-Path $Stage '../../../..')).Path }
$Project = (Resolve-Path -LiteralPath $Project).Path
$Workspace = Split-Path -Parent $Project
if (-not $Exp) { $Exp = Join-Path $Project 'Training/step6/exp_1' }
if (-not $Fixed) { $Fixed = $Project }
if (-not $Alternate) {
    $History = Join-Path $Workspace '.runtime/Training_step6_exp_1_a582860a/fixed'
    if (Test-Path -LiteralPath $History -PathType Container) { $Alternate = $History }
}
if (-not $Dest) { $Dest = Join-Path $Workspace ('exp1_check_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')) }
if (Test-Path -LiteralPath $Dest) { throw '复跑目标已存在，请选择新目录。' }
if (-not $Python) { $Python = Join-Path $Project 'step4/.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw '未发现 Python，请用 -Python 指向可用的 Python 3.12 解释器。' }
foreach ($Root in @($Exp,$Fixed,$Project)) {
    if (-not (Test-Path -LiteralPath $Root -PathType Container)) { throw '请核对原版、历史及项目根目录。' }
}
$ArgsForRun = @('-B',(Join-Path $Stage 'src/replay.py'),'--kit',$Kit,'--dest',$Dest,'--exp',$Exp,'--fixed',$Fixed,'--project',$Project)
if ($Alternate) { $ArgsForRun += @('--alternate',$Alternate) }
if (-not $SkipRaw) { $ArgsForRun += '--raw' }
if (-not $SkipBrowser) { $ArgsForRun += '--browser' }
if ($PlanOnly) {
    [PSCustomObject]@{ExecutableReady=$true;ReadRaw=(-not $SkipRaw);OpenBrowser=(-not $SkipBrowser);HasHistoricalAlternate=([bool]$Alternate);NewDestination=$true;RunsStarted=0}
    return
}
$OldModulePath = $env:NODE_PATH
try {
    $LocalModules = Join-Path $HOME '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'
    if (-not $env:NODE_PATH -and (Test-Path -LiteralPath $LocalModules -PathType Container)) { $env:NODE_PATH=$LocalModules }
    & $Python @ArgsForRun
    if ($LASTEXITCODE -ne 0) { throw '本次复跑未通过或需要人工复核。已保留所有生成记录。' }
    Write-Output (Join-Path $Dest 'summary.json')
} finally {
    $env:NODE_PATH = $OldModulePath
}
