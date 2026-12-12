# 两端架构与代码定位

```mermaid
flowchart LR
  U[实验人员] --> P[A端 Pi / Codex 交互]
  P --> M[A端 MCP / Workbench]
  M --> T[SSH 命令 + SFTP 文件]
  T --> E[B端 CVEntry]
  E --> B[文件桥 / 任务账本]
  B --> G[V16 原生 GUI]
  G --> D[仪器 / 机械臂 / 串口 / 相机]
  G --> H[现场人工控制]
  T --> A[A端数据下载与 v9 分析]
```

| 问题 | 优先查看 |
| --- | --- |
| 对话、追问、模型回合、事件重复或失联 | `cv_workbench/pi/`、`cv_workbench/event_stream.py` |
| 任务授权、人工优先、自动接续 | `cv_workbench/authorization.py`、`collaboration.py`、`autonomy.py`、`supervisor.py` |
| 工作区、任务状态、结果封存 | `cv_workbench/workspace.py`、`service.py`、`storage.py`、`result_bundle.py` |
| SSH 命令、上传下载、身份核对 | `cv_workbench/adapters/ssh.py`、`cv_machine/deploy.py` |
| B 端统一启动与单实例 | `cv_machine/native/Entry.cs`、`DesktopRuntime.cs`、`GuiStartup.cs` |
| 主界面、现场控制、暂停与停止 | `Frm主界面.cs`、`SupervisorUi.cs`、`OperatorControl.cs`、`Priorityqueue.cs` |
| 原生任务执行、启动复位、导出登记 | `AgentWorkflowBridge.cs`、`控制类/三通道分析服务.cs` 及对应设备控制类 |
| 峰分析、基线、参比、分析恢复 | `cv_closed_loop/v9_core/`、`cv_workbench/analysis.py` |

现场运行时，A 端负责模型与业务工具，B 端保留原生 GUI 和 CVEntry，不需要另起一个网页前端或独立 Python MCP。`verification/index.html` 只用于开发机查看本机测试结果。

普通暂停、现场检查及交还权限继续使用原任务。停止后的旧执行代次作废；核对并解除停止后，只能明确开始后续新任务。原生导出失败与重新采集是不同操作，分析或传输重试不能隐式触发重复实验。

初始快照的现场硬件行为尚需单独验收。本机测试通过证明已执行的代码路径，不表示目标仪器、现场驱动和桌面权限已验收。
