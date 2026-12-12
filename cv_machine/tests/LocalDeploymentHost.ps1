param([string]$Installer,[string]$Request,[string]$Mode,[string]$TaskFile)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
$action=$Mode
. ([scriptblock]::Create([IO.File]::ReadAllText($Installer,[Text.Encoding]::UTF8)))
# Only desktop/scheduler APIs are replaced. Files, ZIPs and CVEntry are real.
function Assert-CVDesktop { }
function Set-CVEntryShortcuts { param($State,$Save) @() }
function Get-CVProcesses { }
function Get-ScheduledTask { param($TaskName,$ErrorAction) if(Test-Path -LiteralPath $TaskFile){Read-CVJson $TaskFile} }
function New-ScheduledTaskAction { param($Execute,$WorkingDirectory,$Argument) [pscustomobject]@{Execute=$Execute;WorkingDirectory=$WorkingDirectory;Arguments=$Argument} }
function New-ScheduledTaskPrincipal { param($UserId,$LogonType,$RunLevel) [pscustomobject]@{UserId=$UserId;LogonType=$LogonType} }
function New-ScheduledTaskSettingsSet { param($MultipleInstances,$ExecutionTimeLimit,[switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries) @{} }
function New-ScheduledTask { param($Action,$Principal,$Settings) [pscustomobject]@{Actions=@($Action);Principal=$Principal;State='Ready'} }
function Register-ScheduledTask { param($TaskName,$InputObject,$Xml,[switch]$Force,$ErrorAction) Write-CVJson $TaskFile $InputObject }
function Unregister-ScheduledTask { param($TaskName,$Confirm,$ErrorAction) if(Test-Path -LiteralPath $TaskFile){Remove-Item -LiteralPath $TaskFile} }
try { Start-CVDeployment $Request $action | ConvertTo-Json -Depth 60 -Compress }
catch { @{ok=$false;message=$_.Exception.Message}|ConvertTo-Json -Compress; exit 2 }
