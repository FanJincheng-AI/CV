# CV

**V16 r16 · 2026-12-15**　[Pi 单轮实验](Pi图形工作台.md) · [部署与启动速查](现场部署速查.md) · [现场操作单](现场部署与实验验收.html)。Pi 通过模型工具调用执行明确授权的一轮实验，按需复位，自动校验 CSV 并分析。更新 A 端后仍需单独升级 B 端。已有部署请先预检并保留原执行库。新检出请先完成[开发环境和配置](docs/development.md)。

**Pi 图形工作台**　在已配置工作区的 Windows 电脑上双击 `启动Pi图形工作台.cmd`，可选择已有 JSON、单独请求启动复位、发送单轮指令、查看分析结果和文件位置。正式入口按工作区配置连接执行端。详见[Pi 图形工作台使用说明](Pi图形工作台.md)。

**离线演练入口**　在已安装项目依赖的仓库根目录运行 `.\local-cv.cmd rehearse`，复演一次人工接管、检查后续跑、下一轮调整和重复曲线复核。详见[实验员操作与集成验收](docs/supervised-validation.md)。该演练不连接外部模型、SSH 或真实仪器。

CV 接口源码与 Pi 层协作仓库。初始源码快照来自 D 盘日常交付的 **V16 r12.3 / 2026-12-09**，导入日期为 2026-12-13。

## 代码在哪里

| 目录 | 内容 |
| --- | --- |
| `cv_workbench/` | A 端工作区、任务与授权、MCP、SSH/SFTP、Pi/Codex 交互 |
| `cv_workbench/pi/` | 图形工作台、终端、模型回合、事件、追问与恢复处理 |
| `cv_closed_loop/` | CV 分析、v9 算法和明确标记的合成数据夹具 |
| `cv_machine/native/` | B 端 V16 WinForms 主界面、设备控制、GUI 桥、人工控制和 CVEntry 源码 |
| `cv_machine/b-side/` | B 端桌面入口、安装脚本与空配置模板 |
| `cv_machine/tests/` | 本机部署、统一入口和重复启动的回归测试 |
| `vendor-sdk/` | D 盘构建使用的 4 个 SDK 程序集；设备驱动及现场标定仍由原仪器环境提供 |
| `releases/cv-machine-v16-20261215-r16-one-round/` | 当前默认发布包，含输入超时保护和部署前进程检查 |
| `releases/cv-machine-v16-20261209-r12-3-unified-entry/` | 原版 r12.3 发布包，保持字节一致，供对照和测试 |
| `scripts/` | 原生程序构建、生成开发发布包和校验源码快照 |

源码来源与逐文件 SHA-256 见 [SOURCE_SNAPSHOT.json](SOURCE_SNAPSHOT.json)。业务代码保持 D 盘版本；导入时只调整 SDK 引用路径、配置模板、测试的目录假设和本机测试入口。后续修改以 Git 提交为准。

## 先在本机跑测试

本次验证环境为 **Windows x64、Python 3.14.5、.NET Framework 4.8**。在 PowerShell 中：

```powershell
git clone https://github.com/FanJincheng-AI/CV.git
cd CV
py -3.14 -m venv cv_workbench/.venv
& ./cv_workbench/.venv/Scripts/python.exe -m pip install -r cv_workbench/requirements-dev.txt
& ./cv_workbench/.venv/Scripts/python.exe -m pytest cv_machine/tests -q
& ./cv_workbench/.venv/Scripts/python.exe scripts/check_snapshot.py
```

也可以双击 `启动部署测试.cmd` 查看本机检查页面。它运行仓库自带测试和模拟闭环，不连接 SSH、模型或仪器。历史完整交付验收所附带的运行时与运行日志未纳入仓库。

无硬件、无模型的两轮模拟：

```powershell
$py = (Resolve-Path ./cv_workbench/.venv/Scripts/python.exe).Path
& $py cv_workbench/run.py init ./tmp/demo
$workspace = (Resolve-Path ./tmp/demo/workspace.json).Path
& $py cv_workbench/run.py --workspace $workspace demo
```

`init` 只接受新目录；重复运行时请换目录或使用已有工作区。模拟数据位于 `cv_closed_loop/fixtures/`，不代表真实仪器验收。

## 构建及协作

- [开发、构建与配置](docs/development.md)
- [A/B 两端架构和问题定位](docs/architecture.md)
- [提交 bug 与修复流程](CONTRIBUTING.md)

真实部署需要另外提供 SSH 连接文件、私钥、模型配置、现场点位、设备驱动及物理约束。仓库内 `machine.json` 模板默认禁止实验执行；模型密钥通过 `CV_MODEL_API_KEY` 环境变量提供。配置原生程序后，打开 B 端 GUI 可能初始化设备连接，界面查看与现场运行需分别选择合适环境。

原接口协议保留历史标识 `v15_source_gui` / `v15_gui`；本次原生业务代码版本为 V16。协议标识的名称不表示代码回退为 V15。
