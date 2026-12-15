param([string]$RequestPath, [ValidateSet('Inspect','Apply')][string]$Mode = 'Inspect')
$ErrorActionPreference = 'Stop'

function Read-CVJson([string]$Path) {
    Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}
function Get-CVSHA256([string]$Path) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($Path)
    try { ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant() }
    finally { $stream.Dispose(); $algorithm.Dispose() }
}
function Write-CVJson([string]$Path, $Value) {
    [IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 60), (New-Object Text.UTF8Encoding($false)))
}
function Resolve-CVPath([string]$Base, [string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { throw '缺少路径，不能猜测现场目录。' }
    if ([IO.Path]::IsPathRooted($Value)) { return [IO.Path]::GetFullPath($Value) }
    [IO.Path]::GetFullPath((Join-Path $Base $Value))
}
function Assert-CVPlainPath([string]$Path) {
    $item = $Path
    while ($item) {
        if ((Test-Path -LiteralPath $item) -and ((Get-Item -LiteralPath $item -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "拒绝重解析路径：$item" }
        $parent = Split-Path -Parent $item
        if ($parent -eq $item) { break }; $item = $parent
    }
}
function Get-CVProcesses([string]$EntryPath) {
    $target = [IO.Path]::GetFullPath($EntryPath)
    foreach ($process in Get-Process -ErrorAction Stop) {
        if ($process.ProcessName -eq 'NativeHost' -or $process.ProcessName -like '自动化CV测试平台*') {
            $process
        } elseif ($process.ProcessName -eq 'CVEntry') {
            # A separate installation must not block this one. Fail closed if
            # the process still exists but the executable path is unreadable.
            $image = $null
            try { $image = $process.Path } catch { }
            if ($image -and [IO.Path]::GetFullPath($image) -ne $target) { continue }
            if (Get-Process -Id $process.Id -ErrorAction SilentlyContinue) { $process }
        }
    }
}
function Assert-CVReplaceable([string]$EntryPath) {
    $busy = @(Get-CVProcesses $EntryPath)
    if ($busy.Count) {
        $owners = ($busy | ForEach-Object { "$($_.ProcessName) (PID=$($_.Id))" }) -join ', '
        throw "发现正在运行的进程：$owners。已暂停升级。请核对任务并正常退出相关程序，稍后重新预检。不会强制结束进程。"
    }
    if (Test-Path -LiteralPath $EntryPath -PathType Leaf) {
        # Probe write sharing without truncating or writing any bytes.
        Assert-CVPlainPath $EntryPath
        try {
            $probe = [IO.File]::Open($EntryPath, [IO.FileMode]::Open, [IO.FileAccess]::Write, [IO.FileShare]::None)
            $probe.Dispose()
        } catch {
            throw "CVEntry.exe 文件被占用或没有写权限，已暂停升级。请检查 $EntryPath 后重新预检。"
        }
    }
}
function Get-CVPrimaryDesktopDirectory { [Environment]::GetFolderPath('Desktop') }
function Get-CVShortcutDirectories {
    @((Get-CVPrimaryDesktopDirectory),[Environment]::GetFolderPath('CommonDesktopDirectory')) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique
}
function Set-CVEntryShortcuts($State, [scriptblock]$Save) {
    $shell = New-Object -ComObject WScript.Shell
    $arguments = '--config "'+$State.config_path+'" launch'
    $changed = New-Object Collections.ArrayList
    foreach ($directory in @(Get-CVShortcutDirectories)) {
        $canonical = Join-Path $directory ('CV现场入口-'+$State.config.machine_id+'.lnk')
        $paths = @(if($directory -eq (Get-CVPrimaryDesktopDirectory)){$canonical}) + @(Get-ChildItem -LiteralPath $directory -Filter '*.lnk' -File | ForEach-Object FullName)
        foreach ($path in @($paths | Select-Object -Unique)) {
            $link = $shell.CreateShortcut($path)
            $known = $path -eq $canonical
            if (Test-Path -LiteralPath $path) {
                $target = $link.TargetPath
                $isCV = $target -and ((Split-Path -Parent $target) -eq $State.native) -and ((Split-Path -Leaf $target) -like '自动化CV测试平台*.exe' -or (Split-Path -Leaf $target) -eq 'NativeHost.exe')
                $ours = $target -eq $State.entry_path
                if ($path -eq $canonical -and -not $isCV -and -not $ours) { throw '同名CV快捷方式属于其他程序；未覆盖。' }
                if (-not $isCV -and -not $ours) { continue }
                $known = $true
            }
            if (-not $known) { continue }
            if ((Test-Path -LiteralPath $path) -and $link.TargetPath -eq $State.entry_path -and $link.Arguments -eq $arguments -and $link.WorkingDirectory -eq $State.native) { continue }
            & $Save $path
            $link.TargetPath = $State.entry_path
            $link.Arguments = $arguments
            $link.WorkingDirectory = $State.native
            $link.Description = '统一CV入口；核对版本并复用同一设备实例，不开始实验'
            $link.Save()
            $null=$changed.Add($path)
        }
    }
    @($changed)
}
function Assert-CVDesktop {
    if (-not ('CVDeploySessions' -as [type])) {
        Add-Type -TypeDefinition @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class CVDeploySessions {
 [StructLayout(LayoutKind.Sequential)] struct Session { public int id; public IntPtr name; public int state; }
 [DllImport("wtsapi32.dll")] static extern bool WTSEnumerateSessions(IntPtr s,int r,int v,out IntPtr p,out int count);
 [DllImport("wtsapi32.dll",CharSet=CharSet.Unicode)] static extern bool WTSQuerySessionInformation(IntPtr s,int id,int cls,out IntPtr p,out int bytes);
 [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);
 static string Get(int id,int cls){IntPtr p;int b;if(!WTSQuerySessionInformation(IntPtr.Zero,id,cls,out p,out b))return "";try{return Marshal.PtrToStringUni(p)??"";}finally{WTSFreeMemory(p);}}
 public static string[] ActiveUsers(){IntPtr p;int n;var users=new List<string>();if(!WTSEnumerateSessions(IntPtr.Zero,0,1,out p,out n))throw new Exception("无法检查Windows交互会话");try{int size=Marshal.SizeOf(typeof(Session));for(int i=0;i<n;i++){var s=(Session)Marshal.PtrToStructure(IntPtr.Add(p,i*size),typeof(Session));if(s.id>0&&s.state==0)users.Add(Get(s.id,7)+"\\"+Get(s.id,5));}}finally{WTSFreeMemory(p);}return users.ToArray();}
}
'@
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $matched = $false
    foreach ($name in [CVDeploySessions]::ActiveUsers()) {
        try { if ((New-Object Security.Principal.NTAccount($name)).Translate([Security.Principal.SecurityIdentifier]).Value -eq $identity.User.Value) { $matched=$true } } catch { }
    }
    if (-not $matched) { throw 'SSH账号没有已登录的活动Windows桌面。请先让同一账号保持登录；脚本不能自动登录或解锁。' }
}
function Get-CVState($Request) {
    $configPath = [IO.Path]::GetFullPath($Request.config_path)
    $configDir = Split-Path -Parent $configPath
    $root = Split-Path -Parent $configDir
    if ((Split-Path -Leaf $configDir) -ne 'config' -or (Split-Path -Leaf $configPath) -ne 'machine.json' -or
        [IO.Path]::GetFullPath($Request.entry_path) -ne (Join-Path $root 'bin\CVEntry.exe')) { throw '只支持CV_Machine标准入口与配置布局。' }
    Assert-CVPlainPath $root
    $fresh = -not (Test-Path -LiteralPath $configPath)
    if ($Request.clean_install) {
        if (-not $Request.machine_config -or -not $Request.config_fingerprint) { throw '首次安装必须提供A端填写的machine.json。' }
        $config = $Request.machine_config
    } elseif ($fresh) {
        if (-not $Request.initialize_new_store -or -not $Request.application -or -not $Request.potential_unit -or -not $Request.current_unit) {
            throw '旧配置缺失：请恢复备份；若确实全新部署，显式指定新建执行库、Remote.exe完整路径和真实CSV单位。不要删除旧CVRemote。'
        }
        $config = [pscustomobject]@{schema='cv-machine-config/1';machine_id=$Request.machine_id;data_root='../data';bridge_root='../bridge';application=$Request.application;native_root=(Split-Path -Parent $Request.application);potential_unit=$Request.potential_unit;current_unit=$Request.current_unit;execution_enabled=$false;expected_source_evidence='v15_source_gui'}
    } else { $config = Read-CVJson $configPath }
    if ($config.schema -ne 'cv-machine-config/1' -or $config.machine_id -ne $Request.machine_id -or $config.machine_id -notmatch '^[A-Za-z0-9_-]{1,80}$') { throw '现场配置格式或机器身份不匹配。' }
    if ($config.potential_unit -notin @('V','mV') -or $config.current_unit -notin @('A','mA')) { throw '缺少真实CSV单位，不会猜填。' }
    if ($config.expected_source_evidence -ne 'v15_source_gui') { throw '拒绝把模拟配置当作仪器部署。' }
    $application = Resolve-CVPath $configDir $config.application
    $native = Resolve-CVPath $configDir $config.native_root
    if ((Split-Path -Parent $application) -ne $native -or (Split-Path -Leaf $application) -ne '自动化CV测试平台_Remote.exe' -or -not (Test-Path -LiteralPath $native -PathType Container)) { throw 'application必须是原仪器运行目录中的接入版Remote.exe；原目录必须存在。' }
    foreach ($path in @($application,$native)) { Assert-CVPlainPath $path }
    $data = Resolve-CVPath $configDir $config.data_root
    $bridge = Resolve-CVPath $configDir $config.bridge_root
    if ($Request.expected_data_root -and $data -ne [IO.Path]::GetFullPath($Request.expected_data_root)) { throw '现场data目录与A端连接配置不同，不自动迁移。' }
    if ($data -eq $bridge -or $data.StartsWith($bridge+'\',[StringComparison]::OrdinalIgnoreCase) -or $bridge.StartsWith($data+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'data和bridge必须独立。' }
    foreach ($path in @($data,$bridge)) { Assert-CVPlainPath $path }
    $ledgerPath = Join-Path $data 'ledger.json'
    $receiptPath = Join-Path $root 'installation-v6.json'
    $receipt = $null
    if ($Request.clean_install) {
        Assert-CVPlainPath $receiptPath
        if (Test-Path -LiteralPath $receiptPath) {
            $receipt=Read-CVJson $receiptPath
            if ($receipt.schema -ne 'cv-first-install/1' -or $receipt.config_fingerprint -ne $Request.config_fingerprint) { throw '目标已由另一份配置安装，不覆盖。' }
            if (-not (Test-Path -LiteralPath $configPath)) { throw '安装记录存在但配置缺失，需核对。' }
            $deployedConfig=Read-CVJson $configPath
            foreach ($property in $config.PSObject.Properties) {
                if (($deployedConfig.($property.Name) | ConvertTo-Json -Compress -Depth 20) -cne ($property.Value | ConvertTo-Json -Compress -Depth 20)) { throw 'B端配置安装后发生变化，不能视为同一次安装。' }
            }
        } elseif ((Test-Path -LiteralPath $configPath) -or (Test-Path -LiteralPath $Request.entry_path) -or
                  (Test-Path -LiteralPath $application) -or (Test-Path -LiteralPath ($application+'.remote.json')) -or (Test-Path -LiteralPath $ledgerPath)) {
            throw '首次安装目标已有旧接口或任务库；不会读取为安装参数或自动覆盖。请使用空的新目标位置，或明确选择升级模式。'
        }
    }
    $store = $null
    if (Test-Path -LiteralPath $ledgerPath) {
        $ledger = Read-CVJson $ledgerPath
        if ($ledger.schema -ne 'cv-machine-store/1' -or $ledger.machine_id -ne $config.machine_id -or -not $ledger.store_id) { throw '执行库身份无效。' }
        foreach ($job in $ledger.jobs.PSObject.Properties) { if ($job.Value.state -notin @('completed','failed','stopped','cancelled')) { throw "仍有未完成或未知任务：$($job.Name)。不会覆盖或重建。" } }
        $store = $ledger.store_id
        if ($receipt -and $receipt.store_id -ne $store) { throw '安装记录与执行库身份不同。' }
    } else {
        if (-not $Request.initialize_new_store) { throw '旧执行库缺失；需恢复备份，不能默默生成新store_id。' }
        if ((Test-Path -LiteralPath $data) -and @(Get-ChildItem -LiteralPath $data -Force).Count) { throw 'data非空但缺少执行库，不会重建。' }
        if ((Test-Path -LiteralPath $bridge) -and @(Get-ChildItem -LiteralPath $bridge -Force).Count) { throw 'bridge非空但缺少执行库，不会重建。' }
    }
    $taskName = if ($config.desktop_launch_task) { $config.desktop_launch_task } else { 'CV-Desktop-'+$config.machine_id }
    if ($taskName -notmatch '^[A-Za-z0-9_-]{1,100}$') { throw '桌面任务名无效。' }
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($Request.clean_install -and -not $receipt -and $task) { throw '首次安装目标已有同名桌面任务，请核对旧入口。' }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if ($task) {
        $actions = @($task.Actions)
        $taskSid = if ($task.Principal.UserId -like 'S-1-*') { $task.Principal.UserId } else { (New-Object Security.Principal.NTAccount($task.Principal.UserId)).Translate([Security.Principal.SecurityIdentifier]).Value }
        $legacyTask = $actions.Count -eq 1 -and $actions[0].Execute -eq $application -and -not $actions[0].Arguments
        $workerArguments = '--config "'+$configPath+'" desktop-launch'
        $canonicalTask = $actions.Count -eq 1 -and $actions[0].Execute -eq $Request.entry_path -and $actions[0].Arguments -eq $workerArguments
        if ((-not $legacyTask -and -not $canonicalTask) -or $actions[0].WorkingDirectory -ne $native -or $taskSid -ne $identity.User.Value -or $task.Principal.LogonType -ne 'Interactive' -or $task.State -eq 'Disabled') { throw '已有同名任务不属于本配置的交互入口，不覆盖。' }
    }
    $sidecar = $application+'.remote.json'
    if (Test-Path -LiteralPath $sidecar) {
        $binding = Read-CVJson $sidecar
        if ($binding.schema -ne 'cv-desktop-binding/1' -or [IO.Path]::GetFullPath($binding.machine_config) -ne $configPath) { throw 'Remote.exe已绑定另一配置，不覆盖。' }
    }
    $uptodate = (Test-Path -LiteralPath $Request.entry_path) -and (Test-Path -LiteralPath $application) -and $task -and (Test-Path -LiteralPath $sidecar)
    if ($uptodate) { $uptodate = (Get-CVSHA256 $Request.entry_path) -eq $Request.entry_sha256 -and (Get-CVSHA256 $application) -eq $Request.application_sha256 }
    $launchBinding = Join-Path $native '.cv-launch.json'
    if (Test-Path -LiteralPath $launchBinding) {
        $activeIdentity=Read-CVJson $launchBinding
        if ($activeIdentity.schema -ne 'cv-launch-binding/1' -or $activeIdentity.machine_config -ne $configPath -or $activeIdentity.machine_id -ne $config.machine_id) { throw '原仪器目录已绑定另一统一入口，不能用旧配置覆盖。' }
    }
    if ($uptodate) {
        if (-not $canonicalTask -or -not (Test-Path -LiteralPath $launchBinding) -or -not (Test-Path -LiteralPath (Join-Path $root 'Start-CV.cmd'))) { $uptodate=$false }
        else {
            $active=Read-CVJson $launchBinding
            if (-not $active.launch_files) { $uptodate=$false }
            else {foreach($item in $active.launch_files.PSObject.Properties){if(-not (Test-Path -LiteralPath $item.Name) -or (Get-CVSHA256 $item.Name) -ne $item.Value){$uptodate=$false}}}
            if ($active.schema -ne 'cv-launch-binding/1' -or $active.machine_config -ne $configPath -or $active.entry -ne $Request.entry_path -or $active.entry_sha256 -ne $Request.entry_sha256 -or $active.application_sha256 -ne $Request.application_sha256) { $uptodate=$false }
        }
    }
    if ($Request.enable_execution -and -not $config.execution_enabled) { $uptodate=$false }
    if (-not $uptodate) { Assert-CVReplaceable $Request.entry_path }
    Assert-CVDesktop
    [pscustomobject]@{config=$config;config_path=$configPath;root=$root;application=$application;native=$native;data=$data;bridge=$bridge;store_id=$store;task_name=$taskName;task_exists=[bool]$task;sidecar=$sidecar;entry_path=$Request.entry_path;task_object=$task;canonical_task=[bool]$canonicalTask;launch_binding=$launchBinding;up_to_date=[bool]$uptodate;fresh=$fresh;receipt_path=$receiptPath}
}
function Invoke-CVEntry($Path, $Config, $Operation) {
    $raw = & $Path --config $Config $Operation
    if ($LASTEXITCODE -ne 0) { throw "CV入口检查失败：$raw" }
    $reply = ($raw -join "`n") | ConvertFrom-Json
    if (-not $reply.ok) { throw 'CV入口未确认成功。' }; $reply.data
}
function Repair-CVEntryShortcuts($State) {
    $backup=Join-Path (Split-Path -Parent $State.root) ('deploy-backups\'+[guid]::NewGuid().ToString('N'))
    Assert-CVPlainPath $backup
    New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
    $changes=New-Object Collections.ArrayList
    try {
        $shortcuts=@(Set-CVEntryShortcuts $State {
            param($path)
            Assert-CVPlainPath $path
            $old=$null
            if(Test-Path -LiteralPath $path){$old=Join-Path $backup ($changes.Count.ToString()+'.lnk');Copy-Item -LiteralPath $path -Destination $old -ErrorAction Stop}
            $null=$changes.Add(@{target=$path;old=$old})
        })
        [pscustomobject]@{already_installed=$true;store_id=$State.store_id;backup=$backup;launch_entry=$State.entry_path;shortcuts=$shortcuts;experiment_started=$false}
    } catch {
        $original=$_.Exception.Message;$errors=New-Object Collections.ArrayList
        for($i=$changes.Count-1;$i -ge 0;$i--){$change=$changes[$i];try{if($change.old){Copy-Item -LiteralPath $change.old -Destination $change.target -Force -ErrorAction Stop}else{Remove-Item -LiteralPath $change.target -ErrorAction Stop}}catch{$null=$errors.Add($_.Exception.Message)}}
        throw "快捷方式修复失败：$original；已尝试还原，备份=$backup；还原异常=$($errors -join ';')"
    } finally {Write-CVJson (Join-Path $backup 'restore-map.json') $changes}
}
function Install-CV($Request, $State, [string]$Stage) {
    if ($State.up_to_date) { return (Repair-CVEntryShortcuts $State) }
    $archive = Join-Path $Stage 'CV_Machine.zip'
    if ((Get-CVSHA256 $archive) -ne $Request.archive_sha256) { throw '上传ZIP哈希不一致。' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try { foreach ($entry in $zip.Entries) { if ($entry.FullName -notmatch '^CV_Machine/' -or $entry.FullName -match '(^|[/\\])\.\.([/\\]|$)|:|\\') { throw 'ZIP包含越界路径。' } } } finally { $zip.Dispose() }
    $extract = Join-Path $Stage ('extract-'+[Guid]::NewGuid().ToString('N'))
    [IO.Compression.ZipFile]::ExtractToDirectory($archive,$extract)
    $package = Join-Path $extract 'CV_Machine'
    $manifest = Read-CVJson (Join-Path $package 'package-manifest.json')
    foreach ($file in $manifest.files.PSObject.Properties) {
        if ($file.Name -match '(^|[/\\])\.\.([/\\]|$)|:|^[/\\]') { throw '清单路径无效。' }
        if ((Get-CVSHA256 (Join-Path $package $file.Name)) -ne $file.Value) { throw "包内文件损坏：$($file.Name)" }
    }
    $again = Get-CVState $Request
    if ($again.store_id -ne $State.store_id) { throw '部署前执行库发生变化。' }
    $backup = Join-Path (Split-Path -Parent $State.root) ('deploy-backups\'+[Guid]::NewGuid().ToString('N'))
    Assert-CVPlainPath $backup
    New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
    $changes = New-Object Collections.ArrayList
    $createdTask = $false
    $replacedTask = $false
    $previousTaskXml = $null
    function Save-Target([string]$Target) {
        Assert-CVPlainPath $Target
        $old = $null
        if (Test-Path -LiteralPath $Target) { $old=Join-Path $backup ($changes.Count.ToString()+'.bak'); Copy-Item -LiteralPath $Target -Destination $old -ErrorAction Stop }
        $null=$changes.Add([pscustomobject]@{target=$Target;old=$old})
    }
    try {
        # Check task-registration permission before replacing any production binary.
        if (-not $State.task_exists -or -not $State.canonical_task) {
            if ($State.task_exists) { $previousTaskXml=Export-ScheduledTask -TaskName $State.task_name -ErrorAction Stop }
            $action = New-ScheduledTaskAction -Execute $State.entry_path -Argument ('--config "'+$State.config_path+'" desktop-launch') -WorkingDirectory $State.native
            $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
            $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
            Register-ScheduledTask -TaskName $State.task_name -InputObject (New-ScheduledTask -Action $action -Principal $principal -Settings $settings) -Force -ErrorAction Stop | Out-Null
            $createdTask=-not $State.task_exists;$replacedTask=$State.task_exists
        }
        Assert-CVReplaceable $State.entry_path
        foreach ($name in @('bin/CVEntry.exe','scripts/Install-DesktopEntry.ps1','scripts/Start-CV.ps1','scripts/Deploy-Remote.ps1','Start-CV.cmd','DESKTOP_DEPLOYMENT.md','README.md')) {
            $target = Join-Path $State.root $name; Save-Target $target
            New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
            Copy-Item -LiteralPath (Join-Path $package $name) -Destination $target -ErrorAction Stop
        }
        foreach ($suffix in @('','.config')) {
            $target=$State.application+$suffix; Save-Target $target
            # r3/r6 ship the same companion config; preserve any site customizations.
            if ($suffix -eq '.config' -and (Test-Path -LiteralPath $target)) { continue }
            Copy-Item -LiteralPath (Join-Path $package ('application-overlay/自动化CV测试平台_Remote.exe'+$suffix)) -Destination $target -ErrorAction Stop
        }
        Save-Target $State.config_path
        New-Item -ItemType Directory -Path (Split-Path -Parent $State.config_path) -Force | Out-Null
        $State.config | Add-Member -NotePropertyName desktop_launch_task -NotePropertyValue $State.task_name -Force
        if ($Request.enable_execution) { $State.config.execution_enabled=$true }
        Write-CVJson $State.config_path $State.config
        Save-Target $State.sidecar
        Write-CVJson $State.sidecar @{schema='cv-desktop-binding/1';machine_config=$State.config_path}
        $launchFiles=@{}
        foreach($name in @('Start-CV.cmd','scripts/Start-CV.ps1')) { $path=Join-Path $State.root $name; $launchFiles[$path]=Get-CVSHA256 $path }
        Save-Target $State.launch_binding
        Write-CVJson $State.launch_binding @{schema='cv-launch-binding/1';release=$manifest.release;machine_id=$State.config.machine_id;machine_config=$State.config_path;entry=$State.entry_path;application=$State.application;entry_sha256=$Request.entry_sha256;application_sha256=$Request.application_sha256;launch_files=$launchFiles}
        $shortcuts=@(Set-CVEntryShortcuts $State { param($path) Save-Target $path })
        $initialized = Invoke-CVEntry $Request.entry_path $State.config_path 'init'
        if ($State.store_id -and $initialized.store_id -ne $State.store_id) { throw '执行库身份改变，部署失败。' }
        $health = Invoke-CVEntry $Request.entry_path $State.config_path 'check'
        if ($health.store_id -ne $initialized.store_id) { throw '初始化与检查的执行库不同。' }
        if ($Request.clean_install) {
            Save-Target $State.receipt_path
            Write-CVJson $State.receipt_path @{schema='cv-first-install/1';config_fingerprint=$Request.config_fingerprint;store_id=$initialized.store_id}
        }
        Write-CVJson (Join-Path $backup 'restore-map.json') $changes
        [pscustomobject]@{already_installed=$false;store_id=$initialized.store_id;backup=$backup;execution_enabled=$State.config.execution_enabled;launch_entry=$State.entry_path;shortcuts=$shortcuts}
    } catch {
        $original=$_.Exception.Message
        $rollbackErrors = New-Object Collections.ArrayList
        for ($index=$changes.Count-1;$index -ge 0;$index--) {
            $change=$changes[$index]
            try { if ($change.old) { Copy-Item -LiteralPath $change.old -Destination $change.target -Force -ErrorAction Stop } elseif (Test-Path -LiteralPath $change.target) { Remove-Item -LiteralPath $change.target -ErrorAction Stop } } catch { $null=$rollbackErrors.Add($_.Exception.Message) }
        }
        if ($replacedTask) { try { Register-ScheduledTask -TaskName $State.task_name -Xml $previousTaskXml -Force -ErrorAction Stop | Out-Null } catch { $null=$rollbackErrors.Add($_.Exception.Message) } }
        if ($createdTask) { try { Unregister-ScheduledTask -TaskName $State.task_name -Confirm:$false -ErrorAction Stop } catch { $null=$rollbackErrors.Add($_.Exception.Message) } }
        Write-CVJson (Join-Path $backup 'restore-map.json') $changes
        throw "部署失败：$original；已尝试还原程序/配置，备份=$backup；还原异常=$($rollbackErrors -join ';')。任务库和bridge未删除，新建执行库也保留供核对。"
    }
}
function Start-CVDeployment([string]$Path, [string]$Action) {
    $request = Read-CVJson $Path
    if ($Action -eq 'Inspect') {
        $state = Get-CVState $request
        return @{ok=$true;phase='inspect';application=$state.application;data_root=$state.data;bridge_root=$state.bridge;store_id=$state.store_id;up_to_date=$state.up_to_date;execution_enabled=$state.config.execution_enabled}
    }
    $parent = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $request.config_path))
    Assert-CVPlainPath $parent
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
    $lease = New-Object IO.FileStream((Join-Path $parent '.cvdeploy.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    try {
        $state = Get-CVState $request
        if ($request.expected_store_id -ne $state.store_id) { throw '预检之后执行库身份发生变化。' }
        $result=Install-CV $request $state (Split-Path -Parent $Path)
        @{ok=$true;phase='installed';result=$result;experiment_started=$false}
    } finally { $lease.Dispose() }
}
if ($MyInvocation.InvocationName -ne '.') {
    try { Start-CVDeployment $RequestPath $Mode | ConvertTo-Json -Depth 60 -Compress }
    catch { @{ok=$false;phase=$Mode;message=$_.Exception.Message} | ConvertTo-Json -Compress; exit 2 }
}
