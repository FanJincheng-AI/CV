param([string]$MSBuild)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot

if (-not $MSBuild) {
    $command = Get-Command MSBuild.exe -ErrorAction SilentlyContinue
    if ($command) { $MSBuild = $command.Source }
}
if (-not $MSBuild) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $MSBuild = & $vswhere -latest -products '*' -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' | Select-Object -First 1
    }
}
if (-not $MSBuild -or -not (Test-Path -LiteralPath $MSBuild)) {
    throw '未找到 VS 2022 MSBuild；安装 .NET Framework 4.8 开发工具，或通过 -MSBuild 指定路径。'
}
$compiler = Join-Path (Split-Path -Parent $MSBuild) 'Roslyn\csc.exe'
if (-not (Test-Path -LiteralPath $compiler)) { throw 'MSBuild 目录下未找到 Roslyn/csc.exe。' }
$sourceRoot = Join-Path $repoRoot 'cv_machine\native'
$outputRoot = Join-Path $repoRoot 'artifacts\native'
New-Item -ItemType Directory -Path $outputRoot -Force | Out-Null
$project = Join-Path $sourceRoot '自动化CV测试平台.csproj'
& $MSBuild $project /t:Rebuild /p:Configuration=Debug /p:Platform=x64 '/p:AssemblyName=自动化CV测试平台_Remote' "/p:OutputPath=$outputRoot\" /p:BuildProjectReferences=false /p:GenerateFakes=false /p:UseSharedCompilation=false /nr:false /nologo /verbosity:minimal
if ($LASTEXITCODE -ne 0) { throw 'V16 原生 GUI 编译失败。' }
$entry = Join-Path $outputRoot 'CVEntry.exe'
$arguments = @('/nologo','/target:exe','/platform:x64',"/out:$entry",'/r:System.dll','/r:System.Core.dll','/r:System.Web.Extensions.dll')
$arguments += @('Protocol.cs','DesktopRuntime.cs','OperatorControl.cs','Entry.cs') | ForEach-Object { Join-Path $sourceRoot $_ }
& $compiler @arguments
if ($LASTEXITCODE -ne 0) { throw 'CVEntry 编译失败。' }
Write-Output "已完成编译，未启动设备：$outputRoot"
