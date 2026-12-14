# CV 本地 Agent 验收

使用原生工作台、Pi、Codex 和 v9 分析，执行端限定为独立的本地模拟器。需要验证原版 MCP 与单独 B 端进程之间的协议时，见[协议联调](../cv_lab_sim/README.md)。这两条路径可以分别运行。

## 一次启动自主模拟

在 CV 仓库根目录运行 `.\local-cv.cmd auto`。使用 `.env` 配置的真实模型和 HTTPS 网关，会产生模型用量。每次创建独立的本地模拟工作区。当前入口执行固定目标，最多 3 轮内让左1-1合成样品的氧化峰与还原峰电位差不超过 100 mV。默认使用次轮达标场景。

| 可选参数 | 合成场景 | 预期结束条件 |
|---|---|---|
| `--scenario hit_first` | 首轮 75 mV | 首轮达标 |
| `--scenario hit_second` | 150、75 mV | 次轮达标 |
| `--scenario constant` | 原始文件重复 | 次轮登记数据不可用 |
| `--scenario distinct` | 三份文件不同，峰差均为 150 mV | 三轮耗尽 |
| `--scenario reset_failure` | 复位失败 | 不发出实验任务 |
| `--scenario machine_error` | 执行失败 | 保留原任务，不重发 |

启动器预装首轮原件和限定的模拟实验范围。Agent 看不到授权、解除人工控制、连接真机或通用命令工具。没有审批对话或测试程序代答。模型通过 Pi 的 Codex 客户端及独立 MCP 服务检查状态、复位、核对计划、提交、分析、调参和结案。仅模拟端新增的 `cv_sim_adjust` 接收模型的调参依据、上轮任务号和新值，生成完整批次后调用 `cv_plan_propose`。回执由工作台读取和验证，初始计划与模拟数据始终分开。

模型回合结束后，宿主以实际任务、分析记录和终止条件生成工作台事件。缺少执行回执时仍由模型决定如何继续。连续三次回执无变化、设备异常、未预期交互或达到回合及时间上限时结束运行，记录原因。普通 `chat` 和设备入口保留原有行为。

每次运行打印 `cv_agent_tests/runs/auto-*/01` 路径。查看 `trace.jsonl` 中的模型调用和自动事件、`work/data/decisions.jsonl` 中的业务请求，以及 `work/data/tasks` 下的原始数据与分析。只有核验通过的结案才返回成功。故障注入场景会按预期以非零状态退出。合成曲线用来验证软件流程，未模拟真实电化学响应。

离线回归使用 `.\cv_workbench\.venv\Scripts\python.exe -B cv_agent_tests/test_auto.py`。已完成的模拟批次可用下方的 `verify.py` 独立复核。

## 环境准备

以下 PowerShell 命令都在仓库根目录运行。使用仓库 [README](../README.md) 中的虚拟环境和锁定依赖。测试代码使用断言，运行时请保留断言。命令审批与权限测试还需要 PATH 中可找到安装在 Program Files 下的 PowerShell 7。

```powershell
$py = (Resolve-Path .\cv_workbench\.venv\Scripts\python.exe).Path
& $py -B cv_agent_tests/test_policy.py
& $py -B cv_agent_tests/test_unattended.py
& $py -B cv_agent_tests/check_permissions.py
& $py -B cv_agent_tests/guarded/accept.py
& $py -B cv_agent_tests/run.py --count 4
```

以上命令都不连接外部模型或真实设备。没有旧日志时，权限测试会生成两轮合成结果供审批测试使用。工作台验收通过 stdio 调用真实 MCP 接口，并另测授权范围、复位、故障、回执和结果一致性。固定规则客户端按顺序覆盖首轮达标、原始曲线重复、次轮达标和三轮未达标。固定规则测试不计入模型成绩。

## 本地启动与真实模型

仓库根目录的 `local-cv.cmd` 使用 `cv_workbench/.venv`。参数 `demo` 运行原生合成演示，`check` 检查接口和 Codex 运行时，均不调用模型。`check-model` 会请求模型，`chat` 会打开带事件投递的原生 Pi 会话。普通 chat 使用 `cv_workbench/workspaces/local-env`，不注入批量验收的 Gate 和 Bench。

模型模式使用原版 Pi 要求的独立 Codex CLI，版本见 [runtime.py](../cv_workbench/pi/runtime.py) 的 PINNED_VERSION。本地启动器默认使用 `runtime/codex-<版本>/bin/codex.exe`，也可用 `CV_CODEX_EXE` 指定。环境变量优先于仓库根目录的 `.env`。

| 配置项 | 用途 |
|---|---|
| CV_BASE_URL | 兼容 Responses API 的 HTTPS 网关 |
| CV_MODEL | 批量验收使用 hy4-flash |
| CV_MODEL_API_KEY | 仅本地配置的密钥，禁止提交 |
| CV_TEMP_DIR | 临时目录，默认 tmp/local |
| CV_CODEX_EXE | 可选的独立 Codex 可执行文件路径 |

下面的命令会向已配置的模型服务发送目标、工具说明和会话内容，并产生模型用量。每次启动新建隔离工作区。先检查本地配置，仅在希望调用模型时执行。

```powershell
& $py -B cv_agent_tests/run.py --model --count 1 --scenario hit_second
& $py -B cv_agent_tests/run.py --model --count 20 --scenario matrix --workers 3
```

首条固定目标见 [policy.py](policy.py) 的 GOAL。仅这个已知目标首次进入会话时使用确定性分流。其他输入仍使用原生意图解释器。模型可通过工具了解授权、单位、核验结果和停止条件。工作台每轮接收完整方案，测试程序不以模型回复替代实际提交。

## 初始授权后的无人干预验收

本地模拟入口 `local-cv.cmd chat` 和真实模型批测均关闭通用命令工具，保留 CV MCP、只读环境和原有审批策略。工作台将任务完成事件交回同一会话。Agent 可直接读取分析回执、检查计划和提交后续轮次。交互模式由用户确认初始范围。需要人工接管、补充信息或重新授权时仍会停下来。

真实模型批测的 `series.json` 记录 `operator_mode=initial-grant-only`。测试程序发送一次目标，仅可确认一次通过范围校验的初始实验授权。任何额外审批或提问都写入 `trace.jsonl` 的 `operator_needed` 事件并退出，不代答。主动退出会话不会自动停止已启动的仪器任务。

本地模拟入口对于同一活动授权下仅改写目标文本的请求，直接返回 `ACTIVE_GRANT_LOCKED`，原目标、参数、期限和预算不变。旧版 Codex 可能将协议拒绝显示为 `user rejected MCP tool call`，可对照终端标准错误输出或批次目录中的编号日志。完全相同的重试仍按工作台原有规则处理。范围变化、过期、人工接管、上下文变化等情形仍由原有工作台核验，批测遇到需要人答复的情形即结束该样本。

无人干预通过要求同时满足以下条件。

1. 实际运行和分析记录符合场景，任务、结果文件和结案原因核验通过。
2. 只出现一条目标输入、一次授权答复、一次生效授权，均先于第一次启动。全程无额外审批、人工输入请求或本地命令。
3. 会话正常结案退出。工具调用出错后自行纠正可以计入闭环成功，全程无错误率则另行统计。测试程序不会主动代替 Agent 启动下一轮。

核验入口为 `compare.py`。总样本包含未启动、提前停止和中途请求协助的会话。普通聊天和批测使用相同的命令工具限制，批测另有模拟台与证据检查，成绩仅适用于这一组场景。

## 入口与证据

- [pilot.py](guarded/pilot.py) 在测试进程内把 MCP 入口指向 [server.py](guarded/server.py)。保持原有工具名和输入结构，补充模拟器的工具说明及状态字段。
- [gate.py](guarded/gate.py) 核对授权、现场状态、最新版本、轮数和回执。[lab.py](guarded/lab.py) 提供合成状态、受控曲线和故障场景。曲线随测试场景变化，不能据此评价真实电化学优化或设备动作。
- [reading.py](guarded/reading.py) 与 [ps_parse.ps1](guarded/ps_parse.ps1) 仅供历史审批回放和权限回归，当前真实模型批测不调用它们代答命令请求。
- [scope_text.py](guarded/scope_text.py) 仅在比较授权时处理词间空白、可选礼貌用语和停止条件顺序。实际授权文字、数值、单位及用户原始输入保留。

每批输出在 `cv_agent_tests/runs/<批次目录名>`，终端会打印路径。使用实际目录名替换占位符。下列核验不调用模型。

```powershell
& $py -B cv_agent_tests/verify.py '<批次目录名>'
& $py -B cv_agent_tests/compare.py '<模型批次目录名>' --save
& $py -B cv_agent_tests/command_review.py '<模型批次目录名>' --save
```

使用 `command_review.py` 的 `--previous` 可指定另一模型批次进行对照。每次会话保留用户目标、终端、事件、工作台和模拟器状态。以 `work/data/verified-result.json` 和实际任务为准。若没有结案记录，应先查询原任务，避免重复提交。

旧版 `audit.py`、`replay*.py` 的针对性复核依赖指定历史批次，供已有对应档案的开发者使用。历史轨迹、源码快照、运行数据库、模型配置、密钥与本地报告均不纳入本仓库。新检出环境请使用上面的自包含回归入口。
