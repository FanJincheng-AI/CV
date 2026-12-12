# 有人监督的同一 CV 桌面接入

2026-11-21：运行期连接和接入版首次构造窗口前，新增CV进程冲突检查。发现原版自动化CV测试平台、其他未确认身份的同名前缀进程或NativeHost时，返回CV_PROCESS_CONFLICT并给出名称/PID，不另开、不强杀。只允许复用通过桥身份/进程身份校验的当前接入实例。检查按现有程序名称识别，不能覆盖任意改名的第三方EXE，也不能阻止检查后人员另开未修改原版。

本版修复 SSH/现场双入口：设备只由可见接入版 GUI 持有，SSH 不再直接在后台创建 GUI。连接不开始实验。未验证真实仪器及目标 B 电脑的桌面任务权限。

## 在 B 电脑更新一次

1. 先核对原实验及设备状态，安全结束旧部署并正常退出旧 CV/NativeHost。不强杀、不删除账本或桥目录。
2. 将新包放在独立固定目录；将 application-overlay 中的接入版 EXE 和 config 复制到原来有 SDK、点位、视觉模型及现场配置的仪器运行目录。不要覆盖原版 EXE、DLL 或点位。
3. 沿用原 machine.json 中的 machine_id、data_root、bridge_root、单位及执行开关；新包默认模板不能代替现场配置。application 指向本次接入版 EXE，native_root 为它所在的原仪器目录。迁移到不同包目录时，把 data_root/bridge_root 明确设为原执行库的绝对路径，不能意外新建另一套库。
4. 现场实验人员登录 Windows 并解锁，在该账号 PowerShell 执行（路径按实际安装替换）：

```powershell
& 'C:\CVRemote\CV_Machine\scripts\Install-DesktopEntry.ps1' -Config 'C:\CVRemote\CV_Machine\config\machine.json'
```

脚本会备份配置、写接入版 EXE 旁的 .remote.json、注册当前用户交互桌面任务，并新建“CV现场控制-机器编号”快捷方式。不存密码、不自动登录、不启动仪器、不改变 execution_enabled。脚本拒绝覆盖已有任务和绑定。执行策略由现场已有管理规则处理，不需要全局降低执行策略。

SSH 使用相同 Windows 账号，并须有运行该任务及读写现有桥目录的权限。若实验室使用不同 SSH 账号，须由管理员配置最小任务/文件权限；本脚本不扩大账户权限。任务执行账号需要有原软件所需的设备访问权限。

## 日常使用

- 实验人员手动打开：使用新建的 CV现场控制 快捷方式。直接双击同一个新版接入 EXE 也会读取固定绑定并复用实例。
- 从 SSH 显示 CV：`CVEntry.exe --config <同一machine.json绝对路径> launch`。
- A 端运行新版 Workbench：`python run.py --workspace <workspace.json绝对路径> connect-cv`。进入真实 SSH 工作区 chat 时也会自动执行同样的可见连接检查；check 和 configure_ssh 仍只读，不启动设备。
- 连接后检查 connected=true、gui_visible=true，现场确认窗口和暂停按钮可用。启动可能按原构造函数连接设备，不会点击开始或提交实验。

SSH 与现场只使用这一份接入 EXE、同一 machine.json 和执行库。旧版原 EXE 无法自动变成同一个实例：保留文件作为回退，但日常不要再用原快捷方式启动。机器范围的互斥只约束本次及以后包含同一守卫的接入版，不能强制改造其他厂商程序。

## 明确失败，不隐式重启

- GUI_NOT_VISIBLE：已有接入但没有证明界面可见；核对原进程和会话，不能再开一份抢端口。
- DESKTOP_SETUP_REQUIRED：尚未配置对应桌面任务/绑定，先完成上述一次安装。
- DESKTOP_LAUNCH_FAILED / DESKTOP_LAUNCH_UNCONFIRMED：核对任务历史、现场账号登录解锁和权限；不代表设备启动成功。
- TASK_RECONCILIATION_REQUIRED：原 GUI 失联且仍有未完成/未知任务；先现场核对原实验，不自动重启设备续跑。

单实例检查发生在原窗体构造和设备初始化之前；不同桥目录、不同会话再次启动新版也不能新增设备持有者。锁屏/断开桌面不允许新实验。运行中失去监督时的全设备处置及人工优先锁存仍属于后续独立改造，本版未宣称实现全设备急停。

## 现场验收

现场登录且无实验时，先从 SSH 连接：窗口必须在 B 桌面出现。记录进程 ID，再双击新版快捷方式，必须显示原窗口、进程 ID 不变、没有第二次设备连接及端口占用提示。重新 SSH 连接结果相同。无现场交互桌面时连接必须明确失败；GUI 失联且任务未知时不得自动重启。验证暂停按钮仍能操作，记录真实设备连接结果。本地假设备测试不能替代这些现场结果。
