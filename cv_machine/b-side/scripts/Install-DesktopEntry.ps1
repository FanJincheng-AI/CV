[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Config)
$ErrorActionPreference='Stop'
. ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'Deploy-Remote.ps1'),[Text.Encoding]::UTF8)))
$configPath=(Resolve-Path -LiteralPath $Config).Path
$c=Read-CVJson $configPath
$native=Resolve-CVPath (Split-Path -Parent $configPath) $c.native_root
$bindingPath=Join-Path $native '.cv-launch.json'
if(-not (Test-Path -LiteralPath $bindingPath)){throw '此旧安装入口已统一：请使用当前交付包的一键部署；不会单独注册另一份设备程序。'}
$b=Read-CVJson $bindingPath
if($b.machine_config -ne $configPath -or $b.machine_id -ne $c.machine_id){throw '入口与当前生效配置不同，不覆盖。'}
$backup=Join-Path (Split-Path -Parent (Split-Path -Parent $configPath)) ('shortcut-backup-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
$changes=New-Object Collections.ArrayList
try {
 $state=[pscustomobject]@{config=$c;config_path=$configPath;native=$native;entry_path=$b.entry}
 Set-CVEntryShortcuts $state {param($path) $old=$null;if(Test-Path -LiteralPath $path){$old=Join-Path $backup ($changes.Count.ToString()+'.lnk');Copy-Item -LiteralPath $path -Destination $old};$null=$changes.Add(@{target=$path;old=$old})}
} catch {
 foreach($item in @($changes)) {if($item.old){Copy-Item -LiteralPath $item.old -Destination $item.target -Force}else{Remove-Item -LiteralPath $item.target -ErrorAction SilentlyContinue}}
 throw
} finally {Write-CVJson (Join-Path $backup 'restore-map.json') @($changes)}
Write-Output '仅修复统一快捷方式，未启动CV或实验；计划任务由一键部署统一维护。'
