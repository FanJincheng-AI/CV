[CmdletBinding()]
param([string]$Config=(Join-Path $PSScriptRoot '..\config\machine.json'),[switch]$Info)
$ErrorActionPreference='Stop'
$configPath=(Resolve-Path -LiteralPath $Config).Path
$values=Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
$base=Split-Path -Parent $configPath
$native=if([IO.Path]::IsPathRooted($values.native_root)){[IO.Path]::GetFullPath($values.native_root)}else{[IO.Path]::GetFullPath((Join-Path $base $values.native_root))}
$binding=Get-Content -LiteralPath (Join-Path $native '.cv-launch.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if($binding.schema -ne 'cv-launch-binding/1' -or $binding.machine_config -ne $configPath -or $binding.machine_id -ne $values.machine_id){throw '统一启动绑定与此配置不同；未回退旧版。'}
if((Get-FileHash -LiteralPath $binding.entry -Algorithm SHA256).Hash.ToLowerInvariant() -ne $binding.entry_sha256 -or (Get-FileHash -LiteralPath $binding.application -Algorithm SHA256).Hash.ToLowerInvariant() -ne $binding.application_sha256){throw '启动文件版本与已部署绑定不一致；未启动。'}
if($Info){$binding|ConvertTo-Json -Depth 20;exit 0}
& $binding.entry --config $configPath launch
exit $LASTEXITCODE
