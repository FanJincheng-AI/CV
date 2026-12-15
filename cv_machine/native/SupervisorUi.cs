using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;
using CVRemote;

namespace 自动化CV测试平台
{
    public static class HumanUi
    {
        public static bool RequiresRestart;
        public static bool TryMutation(string operation)
        {
            if(RequiresRestart || OperatorControl.StopLatched || AgentWorkflowBridge.Abandoned)
            {OperatorControl.RecordNotice("停止已锁存，禁止执行："+operation+"。先停止并核对设备，旧软件动作退出后解除停止。");return false;}
            if(operation=="Frm主界面.bt_复位_Click" &&
               (!AgentWorkflowBridge.CanResetAfterPhysicalCheck() || Priorityqueue.已暂停))
            {OperatorControl.RecordNotice("复位未下发。请先处理正在执行、待核对或暂停的任务。可单独交还权限。");return false;}
            if(AgentWorkflowBridge.Active || AgentWorkflowBridge.StartupResetRunning || Priorityqueue.AgentIsBusy)
            {OperatorControl.HumanPause("现场准备操作："+operation);OperatorControl.RecordNotice("已保留人工控制权；当前动作尚未确认结束，本次操作未执行。可查看状态，或停止并现场处理。");return false;}
            OperatorControl.HumanTakeover("现场操作："+operation);
            OperatorControl.RecordNotice("现场人工操作中，需要由 Agent 继续时请交还权限。");return true;
        }
        public static void Pause()
        {
            OperatorControl.HumanPause("现场人员暂停并接管");
            if(!OperatorControl.StopLatched)OperatorControl.RecordNotice(Priorityqueue.已暂停
                ?"已接管，队列已请求暂停。仅交还权限不会自动续跑。"
                :"已接管，当前没有待暂停任务。");
        }
        public static bool ResumeAfterRecheck()
        {
            if(OperatorControl.StopLatched || RequiresRestart || AgentWorkflowBridge.Abandoned)
            {OperatorControl.RecordNotice("停止后不能恢复旧流程；请现场核对并解除停止，只能开始新任务");return false;}
            OperatorControl.HumanTakeover("现场确认并复检；人工继续持有权限");
            return Priorityqueue.恢复();
        }
        public static bool ReturnToAgentAfterCheck(bool continuePausedTask)
        {
            if(RequiresRestart || OperatorControl.StopLatched || AgentWorkflowBridge.Abandoned)
            {OperatorControl.RecordNotice("停止锁存、旧会话或待重启状态不能继续旧任务；请先核对现场状态");return false;}
            bool wasPaused=Priorityqueue.已暂停;
            if(continuePausedTask && wasPaused && !ResumeAfterRecheck())
            {OperatorControl.RecordNotice("原任务复检/恢复未通过，人工继续持有权限，未交还");return false;}
            if(!OperatorControl.ReleaseToAgent())
            {if(continuePausedTask && wasPaused)OperatorControl.HumanPause("交还权限失败，保持暂停");OperatorControl.RecordNotice("交还失败，人工继续持有权限");return false;}
            OperatorControl.RecordNotice(!wasPaused?"已交还agent权限，未启动新动作。":
                continuePausedTask?"检查完成，已恢复队列并交还agent权限。":"已交还agent权限。队列保持暂停，检查后可点击“检查完成并继续”。");
            return true;
        }
        public static DialogResult LocalNotice(string text,string caption="",MessageBoxButtons buttons=MessageBoxButtons.OK,MessageBoxIcon icon=MessageBoxIcon.None,MessageBoxDefaultButton defaultButton=MessageBoxDefaultButton.Button1)
        {
            if(buttons!=MessageBoxButtons.OK)return MessageBox.Show(text,caption,buttons,icon,defaultButton);
            OperatorControl.RecordNotice(text);return DialogResult.OK;
        }
    }

    public static class SupervisorUi
    {
        static Form panel;
        static Thread thread;
        public static void Start()
        {
            var ready=new ManualResetEventSlim();Exception failure=null;
            thread=new Thread(()=>
            {
                try
                {
                    var form=new Form {Text="CV现场控制",Width=580,Height=350,TopMost=true,StartPosition=FormStartPosition.Manual};
                    form.Location=new Point(Screen.PrimaryScreen.WorkingArea.Right-form.Width-15,40);
                    var state=new Label {Dock=DockStyle.Top,Height=75,Padding=new Padding(10),Font=new Font("微软雅黑",11)};
                    var notice=new Label {Dock=DockStyle.Fill,Padding=new Padding(10),AutoEllipsis=true};
                    var controls=new FlowLayoutPanel {Dock=DockStyle.Bottom,Height=110,Padding=new Padding(8)};
                    Action<string,Action> button=(text,action)=>
                    {
                        var item=new Button {Text=text,Width=170,Height=40};
                        if(text.StartsWith("停止"))item.BackColor=Color.LightCoral;
                        item.Click+=(s,e)=> {try{action();}catch(Exception ex){OperatorControl.RecordNotice(ex.Message);}};
                        controls.Controls.Add(item);
                    };
                    button("接管并暂停",()=>HumanUi.Pause());
                    button("停止并锁住后续动作",()=>OperatorControl.HumanStop("现场人员点击停止"));
                    button("交还agent权限",()=>
                    {
                        HumanUi.ReturnToAgentAfterCheck(false);
                    });
                    button("检查完成并继续",()=>
                    {
                        HumanUi.ReturnToAgentAfterCheck(true);
                    });
                    button("核对后解除停止",()=>
                    {
                        if(!OperatorControl.StopLatched)
                        {
                            OperatorControl.RecordNotice(!AgentWorkflowBridge.CanResetAfterPhysicalCheck() || Priorityqueue.已暂停
                                ?"未锁停，无需解除。可交还权限，复位前请先处理原任务。"
                                :"当前未锁停。仪器复位请用主界面“复位”，或交还权限后由 Pi 发起。");
                            return;
                        }
                        if(!AgentWorkflowBridge.CanResetAfterPhysicalCheck())
                        {OperatorControl.RecordNotice("停止已锁定，仍有任务或停止回执待核对，暂不能解除。");return;}
                        if(MessageBox.Show("请现场确认全部设备已安全停止。解除停止不会执行复位、恢复旧任务或开始实验；旧软件任务必须全部退出。是否已完成现场核对？","现场复位",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
                        OperatorControl.ClearStopAfterPhysicalCheck();HumanUi.RequiresRestart=false;
                        OperatorControl.RecordNotice("已解除停止，人工继续持有权限；可另行交还权限。旧任务不会恢复，没有执行设备复位或新实验。");
                    });
                    form.Controls.Add(notice);form.Controls.Add(state);form.Controls.Add(controls);
                    var timer=new System.Windows.Forms.Timer {Interval=150};
                    timer.Tick+=(s,e)=>
                    {
                        var facts=OperatorControl.Snapshot();
                        state.Text=OperatorControl.StopLatched?"已请求停止并锁存；全部设备物理停止尚未确认":OperatorControl.HumanHasControl?"人工控制中：agent不能开始或恢复设备动作":"agent可在授权内操作；现场按钮始终可用";
                        state.ForeColor=OperatorControl.StopLatched?Color.DarkRed:Color.DarkGreen;
                        notice.Text=IO.Str(facts,"notice")+"\r\n"+IO.Str(facts,"reason")+"\r\n"+IO.Str(facts,"persistence_error");
                    };
                    // Closing this panel must not remove the independent stop entry.
                    form.FormClosing+=(s,e)=> {if(e.CloseReason==CloseReason.UserClosing){e.Cancel=true;OperatorControl.RecordNotice("实验期间请保留现场控制面板；退出请关闭CV主窗口");}};
                    panel=form;form.Shown+=(s,e)=>{timer.Start();ready.Set();};
                    Application.Run(form);timer.Dispose();
                }
                catch(Exception ex){failure=ex;ready.Set();}
            });
            thread.IsBackground=true;thread.SetApartmentState(ApartmentState.STA);thread.Start();
            if(!ready.Wait(5000) || failure!=null)throw new InvalidOperationException("独立现场控制界面未能启动",failure);
        }
        public static void Close()
        {if(panel!=null && !panel.IsDisposed)panel.BeginInvoke(new Action(()=>{Application.ExitThread();}));}
    }
}
