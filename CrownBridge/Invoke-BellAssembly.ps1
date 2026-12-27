#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateRange(1,9999)][int[]] $Branches,
    [string] $BridgeDirectory = $PSScriptRoot,
    [string] $Calls,
    [string] $ResultDirectory,
    [ValidateRange(0.25,1.0)][double] $Pace=0.32
)
$ErrorActionPreference='Stop'
$entry=Join-Path $BridgeDirectory 'assembly_series.py'
if (-not (Test-Path -LiteralPath $entry -PathType Leaf)) {
    throw '请设置 -BridgeDirectory 为已连接贝尔 test 的 CrownBridge 目录'
}
if (-not $Calls) {
    $Calls=Join-Path $BridgeDirectory '..\Flange\Flange-CN-M.calls.json'
}
if (-not $ResultDirectory) {
    $ResultDirectory=Join-Path $BridgeDirectory ('..\Flange\benchmark\assembly-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
}
if (Test-Path -LiteralPath $ResultDirectory) {throw '请使用新的结果目录'}
$record=(Get-Item -LiteralPath $Calls).FullName
$paceValue=$Pace.ToString([Globalization.CultureInfo]::InvariantCulture)
& py -3.10 -X utf8 -B -u $entry $ResultDirectory @Branches --calls $record --pace $paceValue
if ($LASTEXITCODE -ne 0) {throw "建模暂停，查看 $ResultDirectory 中的 progress.jsonl。请先检查贝尔实际状态，避免重复提交。"}

