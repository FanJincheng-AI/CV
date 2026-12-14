# CV 实验员离线演练

本分支以 `fix/offline-workbench-handoff` 的 431ad66 为基础，合入 `fix/cv-validation` 的 9837016。沿用原有人工接管、停止锁存、任务编号、v9 和原生 GUI。下列演练使用全新模拟工作区，不需要实验室连接文件、SSH、真实仪器或模型密钥。

## 跟着实验员做一次

安装仓库 README 所列 Python 依赖后，在仓库根目录运行：

```powershell
.\local-cv.cmd rehearse
```

非 Windows 环境可在项目 Python 环境里执行 `python -B cv_lab_sim/rehearse.py`。使用脚本预设的实验员发言和结构化意图，工作台实际处理交接、提交、下载和分析。不会读现场配置或自动代答真实会话。成功时在 `cv_lab_sim/runs/operator-*/rehearsal.json` 中记录事件和两个结果页路径。

| 环节 | 实验员的意图 | 应看到的行为 |
|---|---|---|
| 方案和授权 | 导入合成首轮原件，左1-1，最多两轮。允许规定范围内调整扫速 | 保留原件，生成一次授权，收到模拟复位回执 |
| 暂停 | “我要检查，先接管并暂停当前实验。” | 原任务等待人工 |
| 漏掉检查确认 | “交还并继续当前轮。” | 追问现场检查是否完成，仍暂停 |
| 恢复 | “检查完成，没改条件，交还并继续原任务。” | 保留任务号，完成第一轮回传和 v9 分析 |
| 改下一轮 | “仅下一轮左1-1扫描速率改为0.03，先不交还。” | 变更已登记，人工仍持权 |
| 交还 | “交还并继续余下轮次，沿用刚才的改动。” | 新任务号，重复相同请求找回同一任务 |
| 核对 | 内置模拟器两轮刻意使用相同样品文件 | 两次分析可完成。结果页和 Pi 提示重复，记录 analysis_unusable，停止优化 |

只能依据现场实际情况确认检查完成。普通暂停可恢复原任务，已停止的旧任务不能恢复。现场面板“交还agent权限”保持暂停，“检查完成并继续”会尝试恢复并交权。A 端的“暂停后续实验”不停止当前动作。任何停止请求或软件终态均不能证明所有设备已经物理停止。

## 工作台核验规则

- Agent 新任务在登记前、暂存后提交前分别核对控制权、当前会话、复位、忙碌和就绪状态。若适配器提供 `site_readiness` 布尔映射，任一未通过即阻止提交。旧设备没有此字段时保留原有检查，未知的样品、耗材、清洗和归位状态须由现场核对。模拟回执不代表实物读回。
- 自主规划使用同一目标最新一轮及其已完成分析。生成和实际派发都检查父任务。人工确认的下一轮沿用专门的交接路径和剩余预算。仅改参数不能重排原有样品。
- 新客户端可给 `cv_plan_propose` 传入 `declared_changes`，如 `[{"path":["分析仪参数","左1-1","扫描速率"],"value":0.03}]`。删除用 `removed=true`，顺序变化用 `["sample_order"]` 和完整的新顺序。工作台比较声明与实际差异，拒绝漏报和错报。兼容旧客户端省略声明，仍计算并保存差异，使用 `cv_plan_inspect.verified_changes` 回读。自然语言理由不会被当作可验证的数值声明。
- 返回数据要与任务、计划、清单、执行结束记录、样品及参比位置、分组、通道和单位相符。样品 `submitted_cv` 是提交参数，不能充当仪器实际采用参数的证据。自定义旧模拟端需返回这一字段。参比可能使用独立参数。
- 同一目标、同一位置和样品身份下，核对先前已分析并登记的样品文件哈希。相同字节触发 `duplicate_samples` 和 `data_review_required`。分开显示数据复核与数值分析状态。自主目标不能据此自动继续优化或宣告达标。明确授权的固定复测保留原逻辑。重复文件本身无法证明物理复测或数据造假。升级前未保存哈希的历史轮次需在原任务重新分析后才能参与比较。
- 结案必须关联该目标最新任务。已结案的原回执可复用，不能借重试修改依据。分析失败只处理分析，传输错误只处理回传。回执身份矛盾时保留原任务核对。

## 开发者离线复验

使用新工作区，保留 Python 断言。命令从仓库根目录执行。

```powershell
$py = (Resolve-Path .\cv_workbench\.venv\Scripts\python.exe).Path
& $py -B -m pytest cv_machine/tests tests/offline -q -p no:cacheprovider
& $py -B cv_lab_sim/run.py
& $py -B cv_agent_tests/test_policy.py
& $py -B cv_agent_tests/test_unattended.py
& $py -B cv_agent_tests/check_permissions.py
& $py -B cv_agent_tests/guarded/accept.py
& $py -B cv_agent_tests/run.py --count 4
$batch = Get-ChildItem cv_agent_tests/runs -Directory -Filter 'offline-*' | Sort-Object Name -Descending | Select-Object -First 1
& $py -B cv_agent_tests/verify.py $batch.Name
```

- [独立 B 端协议模拟](../cv_lab_sim/README.md)覆盖四位置、3+1 分组、每轮十份文件、第二组失败和复位失败。这个专用模拟端刻意拒绝中断。普通接管与暂停请用 rehearse。
- [Agent 验收](../cv_agent_tests/README.md)包含初始授权、读取权限、MCP、回执和故障。权限测试依赖 PowerShell 7。无历史档案时部分检查使用合成数据，一条历史重放用例跳过。
- 四种固定规则场景依次检验首轮达标、重复文件、次轮达标和三轮耗尽。特定目标、限额和合成曲线只用于验收。一次授权的无人干预检查可以验证协议和轨迹；离线成绩不能推断真实模型成功率。
- 普通双击“启动部署测试.cmd”只跑原部署检查及基础模拟。不要把 `chat`、`check-model` 或 `--model` 混入无模型演练。
