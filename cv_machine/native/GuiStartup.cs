// Called BEFORE constructing the main form; equipment opens only after Shown.
using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using CVRemote;

namespace 自动化CV测试平台
{
    public static class GuiStartup
    {
        [STAThread] public static void Run(string[] args)
        {
            try
            {
                DesktopRuntime.RequireInteractive();
                string sidecar=Application.ExecutablePath+".remote.json";
                if(!File.Exists(sidecar))throw new Fault("DESKTOP_SETUP_REQUIRED","请先运行桌面接入安装，再使用统一CV快捷方式");
                var binding=IO.Read(sidecar);
                if(IO.Str(binding,"schema")!="cv-desktop-binding/1")throw new Fault("DESKTOP_SETUP_REQUIRED","桌面绑定版本不兼容");
                var config=new MachineConfig(IO.Str(binding,"machine_config"));config.Units();
                if(!String.Equals(Path.GetFullPath(Application.ExecutablePath),config.Application,StringComparison.OrdinalIgnoreCase))throw new Fault("APPLICATION_IDENTITY_MISMATCH","此接入配置不属于当前CV程序");
                if(args.Length!=0 && (args.Length!=4 || args[0]!="--agent-workflow" || !String.Equals(Path.GetFullPath(args[1]),config.Bridge,StringComparison.OrdinalIgnoreCase) || args[2]!=config.Potential || args[3]!=config.Current))throw new Fault("APPLICATION_IDENTITY_MISMATCH","启动参数与固定桌面接入配置不同");
                LaunchBinding.Require(config); // Validate before any device constructor, including direct opens.
                using(var owner=new DesktopOwner(DesktopOwner.ProductionScope))
                {
                    if(!owner.Owns)return; // Existing owner receives activation; no device constructor runs.
                    DesktopRuntime.RequireNoOtherCv(); // Before any form/device initialization, including direct opens.
                    OperatorControl.Initialize(config.Bridge);
                    HumanUi.RequiresRestart=OperatorControl.StopLatched;
                    using(IO.Lock(Path.Combine(config.Root,"endpoint.lock")))
                    {
                        var ledger=IO.Read(Path.Combine(config.Root,"ledger.json"),64000000);
                        if(IO.Obj(ledger["jobs"]).Values.Select(IO.Obj).Any(j=>!new[]{"completed","failed","stopped","cancelled"}.Contains(IO.Str(j,"state"))))throw new Fault("TASK_RECONCILIATION_REQUIRED","仍有未完成或未知任务，先现场核对设备；不会重新初始化设备续跑");
                    }
                    AgentWorkflowBridge.AcquireLaunchLease(config.Bridge);
                    SupervisorUi.Start();
                    var form=new Frm主界面();
                    var timer=new Timer { Interval=200 };
                    timer.Tick+=(s,e)=> { if(owner.ActivationRequested()) { form.Show();if(form.WindowState==FormWindowState.Minimized)form.WindowState=FormWindowState.Normal;form.Activate(); } };
                    form.Shown+=(s,e)=> { new AgentWorkflowBridge(form,config.Bridge,config.Potential,config.Current);timer.Start(); };
                    form.FormClosed+=(s,e)=>timer.Dispose();
                    form.FormClosed+=(s,e)=>SupervisorUi.Close();
                    form.FormClosing+=(s,e)=>
                    {
                        if(AgentWorkflowBridge.Active || Priorityqueue.AgentIsBusy)
                        {e.Cancel=true;OperatorControl.HumanStop("现场关闭运行中的CV，先停止并核对设备");}
                    };
                    Application.Run(form);
                }
            }
            catch(Exception ex) { MessageBox.Show(ex.Message,"CV桌面接入",MessageBoxButtons.OK,MessageBoxIcon.Warning); }
        }
    }
}
