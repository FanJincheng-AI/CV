[CmdletBinding()]
param([switch]$InspectOnly, [switch]$ConfigureOnly, [switch]$EnableExecution, [switch]$UpgradeExisting, [string]$MachineConfig, [switch]$PackageInfo, [string]$Package, [switch]$AllowArchivePackage)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project 'cv_workbench\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '未找到A端现有项目Python环境，请先安装Workbench。' }
$deployArguments = @((Join-Path $project 'cv_machine\launch.py'),'deploy')
if ($PackageInfo) { $deployArguments += '--package-info' }
if ($AllowArchivePackage) { $deployArguments += '--allow-archive-package' }
if ($Package) { $deployArguments += @('--package',$Package) }
if ($InspectOnly) { $deployArguments += '--inspect-only' }
if ($ConfigureOnly) { $deployArguments += '--configure-only' }
if ($UpgradeExisting) { $deployArguments += '--upgrade-existing' }
if ($MachineConfig) { $deployArguments += @('--machine-config',$MachineConfig) }
if ($EnableExecution) { $deployArguments += '--enable-execution' }
& $python @deployArguments
if ($LASTEXITCODE -ne 0) { throw '部署未完成，详见上述错误及部署记录。' }
