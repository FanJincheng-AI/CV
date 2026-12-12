# 开发、构建与配置

## Python 与 Pi 层

本次验证使用 Python 3.14.5；依赖版本来自 D 盘 `requirements.lock.txt`。开发环境安装 `cv_workbench/requirements-dev.txt`，按根目录 README 运行本机测试。业务源码按仓库位置加载，不要求放在 D 盘。

MCP 和模拟测试可以独立于模型运行。需要 Pi 交互时，另外安装独立 **Codex CLI 0.153.2**，用 `cv_workbench/run.py --workspace <绝对路径> pi-init --runtime <codex.exe绝对路径>` 创建工作区配置，再填写模型及服务地址。密钥只放在配置所指定的环境变量中。启动帮助可通过 `启动Agent.cmd --help` 查看。

`runtime/`、Python 虚拟环境和用户 Codex 配置均不入库。仓库内 `cv_machine/deploy-config/pi.json` 是空白示例，需按各自环境配置，不包含原模型服务地址。

## C# 原生界面与 CVEntry

使用 Visual Studio 2022 的 MSBuild 与 .NET Framework 4.8 开发工具，目标为 x64。原生项目在 `cv_machine/native/自动化CV测试平台.csproj`。SDK 引用统一指向仓库 `vendor-sdk/`，无需复制到源代码的 `bin/Debug`。

```powershell
& ./scripts/Build-Native.ps1
# 如果未自动找到 MSBuild，可显式指定：
& ./scripts/Build-Native.ps1 -MSBuild 'C:/path/to/MSBuild.exe'
```

脚本只编译，不启动 GUI 或连接设备。产物位于 `artifacts/native/`：`CVEntry.exe`、`自动化CV测试平台_Remote.exe` 及运行依赖。

生成独立开发发布包：

```powershell
& ./cv_workbench/.venv/Scripts/python.exe scripts/package_native.py --release cv-machine-v16-my-fix
```

输出为 `artifacts/CV_Machine.zip`。脚本用原 r12.3 包作为安装结构模板，替换编译产物及对应源码，重算包清单，不替换默认交付包。需要真正部署时，先审阅开发包，按当前部署程序显式选择包和配置。

## 现场配置

- `cv_machine/deploy-config/machine.json`：填 B 端 `application`、`native_root`、实际电流/电位单位；默认 `execution_enabled=false`。
- `cv_machine/deploy-config/pi.json`：各人独立配置 Codex 可执行文件、模型和服务；密钥不写 JSON。
- SSH 文件：按 `cv_workbench/adapters/ssh.py` 的参数创建本机连接配置，放在已忽略的 `cv_workbench/ssh-connection.lab.json`。`configure_ssh.py --help` 可查看初始化参数；该命令会实际连接目标。
- 物理限制：复制 `cv_workbench/site-physical-policy.example.json` 为 `site-physical-policy.json`，由现场人员核对体积适用范围等设置。
- 原软件点位、相机模型、驱动和实验数据不在本仓库内；沿用现场有效版本。

## 验证范围

`cv_machine/tests/` 包括本机传输替身、临时安装目录和统一入口测试。它会启动本地 PowerShell/CVEntry 辅助进程，不连接真实 SSH，不提交实验。通过 `demo` 运行的两轮闭环是合成数据。

.NET Framework 的 ZIP 解压仍有路径长度限制；本机验证入口将安装测试夹具放在系统临时目录，报告保存在 `verification/runs/`。手动指定 pytest 的 `--basetemp` 时请使用短路径。

`scripts/check_snapshot.py` 对照初始导入清单，并验证原发布包内部哈希。更改源码后出现的快照差异可预期，不应为让该命令通过而改写初始来源记录。
