# CV 离线联调

从仓库根目录运行。`cv_lab_sim/run.py` 启动原版 `cv_workbench/run.py mcp`，用 MCP 客户端访问它。工作台通过原版 `local_process` 适配器与 `device.py` 通信。后者仅实现联调需要的 `cv-machine/1` 操作，使用本地目录和合成数据。脚本不读取现有站点配置，也不启动 CV 桌面程序、SSH、串口或设备驱动。

## 运行

使用安装了 `cv_workbench/requirements.lock.txt` 所列依赖的 Python。此处用 Windows 和 Python 3.13 验证。Windows 入口文件使用 ASCII 编码，解释器和代码路径应仅含 ASCII 字符。

```powershell
& .\cv_workbench\.venv\Scripts\python.exe -B .\cv_lab_sim\run.py
```

默认顺序执行三种情景，也可在命令末尾指定 `normal`、`group_failure` 或 `reset_failure` 单独运行。每次都新建 `cv_lab_sim/runs/时间戳/`，不会续用旧任务。全部选中情景都打印 `PASS` 且进程返回 0 表示验证通过。不要用 `-O` 关闭断言。

## 如何理解结果

| 情景 | 验证内容 |
| --- | --- |
| `normal` | 首次连接后复位。模拟操作员授权两轮。每轮提交同一键两次，只执行一个批次。每批 4 个位置，按 3+1 分组。第二轮沿用当前会话的复位记录，运行中尝试暂停被拒绝。每轮取回并校验 10 个文件，再调用工作台原有 v9 分析。 |
| `group_failure` | 第二组开始时注入故障。保留第一组的 6 份 CSV，停止推进，不封存清单。工作台拒绝列出成果、分析和提交新任务。 |
| `reset_failure` | 复位从运行中转为失败，客户端终止本轮，没有任务进入执行队列。 |

查看 `summary.json` 获取实测耗时、任务编号、状态和结果页路径。每个情景下的 `calls.jsonl` 逐次记录 MCP 请求、响应和耗时，`B/device.jsonl` 记录执行端接收的消息、复位、分组和状态变更。`B/state.json` 保留执行端最终状态。正常完成后，`A/data/tasks/任务编号/result-index.html` 可以查看分析结果。

## 边界

- 客户端按规则读取状态，另用模拟操作员身份授权。漏复位、未授权、重复提交、运行中暂停和故障后再提交都是故意发出的测试请求，不能用作真机操作流程。未接入大模型。
- 只在本地模拟会话。协议中的 `desktop_demo` 是工作台演示模式要求的标识。后台时钟随测试进程运行，任务无需客户端逐步下发动作，退出测试进程后时钟也会退出。
- 批次不可打断、故障锁定并交还人工是模拟端设定。`all_devices_stopped=false` 表示没有全设备停止的确认。执行失败不能据此推断真实仪器状态。
- 输入由原仓库的合成样例扩展，曲线复用 `cv_closed_loop/fixtures/v9` 的两份 CSV。分析结果标为 `synthetic` 和 `hardware_verified=false`。仅检验协议、样品映射、文件与分析链路，不验证实验参数、设备动作或电化学规律。
