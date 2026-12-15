// Adapted from the existing AgentWorkflowBridge: same V15 form and same native queue.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using CVRemote;
using System.Diagnostics;
using System.Threading;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public sealed class AgentWorkflowBridge
    {
        readonly Frm主界面 form;
        readonly string root,potential,current,machine,store,session=Guid.NewGuid().ToString("N");
        readonly System.Windows.Forms.Timer timer=new System.Windows.Forms.Timer();
        readonly FileStream lease;
        static FileStream launchLease;
        static AgentWorkflowBridge instance;
        static readonly object noticeLock=new object();
        static readonly List<object> notices=new List<object>();
        readonly object recordsLock=new object();
        readonly List<Dictionary<string,object>> curves=new List<Dictionary<string,object>>();
        readonly HashSet<string> extras=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        string job,phase,lastState="",lastCommand="",taskOutput;
        Dictionary<string,object> request;
        long sequence;
        bool polling,producerFinished,processingControl,executionStarted;
        static volatile bool active,abandoned;
        static int stopCallbacks;
        public static bool Active {get{return active;} private set{active=value;}}
        public static bool Abandoned {get{return abandoned;} private set{abandoned=value;}}
        public static bool RemoteMode {get; private set;}
        public static bool StartupResetRunning {get; private set;}
        Dictionary<string,object> resetState;
#if DESKTOP_DEMO
        const string Evidence="desktop_demo";
#elif CONTRACT_FIXTURE
        const string Evidence="contract_fixture";
#else
        const string Evidence="v15_source_gui";
#endif
        public static void AcquireLaunchLease(string directory)
        {
            if(!Path.IsPathRooted(directory) || !Directory.Exists(directory))throw new InvalidDataException("桥目录未初始化");
            if(launchLease==null)launchLease=new FileStream(IO.Under(directory,"broker.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
            RemoteMode=true;
        }
        public AgentWorkflowBridge(Frm主界面 existingForm,string directory,string potentialUnit,string currentUnit)
        {
            AcquireLaunchLease(directory);lease=launchLease;
            form=existingForm;root=Path.GetFullPath(directory);potential=potentialUnit;current=currentUnit;
            OperatorControl.Initialize(root);
            OperatorControl.RecoveryReady=CanResetAfterPhysicalCheck;
            OperatorControl.RecoveryCleared=()=>{
                Abandoned=false;
                Priorityqueue.清空队列();
                // Stop may have drained the queue already. The form still needs
                // a notification after the latch is cleared even in that case.
                if(!Priorityqueue.恢复())Priorityqueue.重新发布状态();
                Ready();
            };
            OperatorControl.PauseRequested+=HumanPause;
            OperatorControl.StopRequested+=HumanStop;
            if((potential!="V" && potential!="mV") || (current!="A" && current!="mA"))throw new InvalidDataException("CSV单位必须显式匹配");
            var setup=IO.Read(IO.Under(root,"machine.json"));machine=IO.Str(setup,"machine_id");store=IO.Str(setup,"store_id");
            if(IO.Str(setup,"schema")!="cv-gui-bootstrap/1")throw new InvalidDataException("桥身份配置不兼容");
            Abandoned=Directory.GetDirectories(root).Any(d=>File.Exists(Path.Combine(d,"accepted.json")) && !File.Exists(Path.Combine(d,"completion.json")));
            instance=this;timer.Interval=250;timer.Tick+=Tick;
            Priorityqueue.任务异常+=QueueError;
            form.FormClosed+=(s,e)=>{timer.Stop();Priorityqueue.任务异常-=QueueError;OperatorControl.PauseRequested-=HumanPause;OperatorControl.StopRequested-=HumanStop;lease.Dispose();};
            timer.Start();Ready();
        }
        string PathFor(string name){return IO.Under(IO.Under(root,job),name);}
        Dictionary<string,object> Identity()
        {return new Dictionary<string,object>{{"task_id",job},{"plan_sha256",request["plan_sha256"]},{"original_sha256",request["original_sha256"]},{"gui_session_id",request["gui_session_id"]},{"evidence",Evidence},{"hardware_verified",false}};}
        static string OutputRoot()
        {string directory=Setting.ReadItem("分析仪保存路径");if(String.IsNullOrWhiteSpace(directory))directory="分析仪数据";return Path.GetFullPath(Path.IsPathRooted(directory)?directory:Path.Combine(Application.StartupPath,directory));}
        public static string AnalysisOutputDirectory(string configured)
        {
            var bridge=instance;
            if(bridge!=null && Active && bridge.taskOutput!=null)return bridge.taskOutput;
            return Path.GetFullPath(Path.IsPathRooted(configured)?configured:Path.Combine(Application.StartupPath,configured));
        }
        object[] ConfigSummary()
        {
            return new[]{"点位数据.json","参比分析仪参数.json","多工位加液配置数据.json"}.Select(name=>
            {string path=Path.Combine(Application.StartupPath,name);return (object)new{name=name,exists=File.Exists(path),sha256=File.Exists(path)?IO.FileHash(path):""};}).ToArray();
        }
        void Ready()
        {
            object[] notifications;lock(noticeLock)notifications=notices.ToArray();
            IO.Write(IO.Under(root,"ready.json"),new{protocol="cv-gui/2",machine_id=machine,store_id=store,gui_session_id=session,
                heartbeat_unix=IO.Now(),evidence=Evidence,hardware_verified=false,active_task=job,abandoned=Abandoned,
                gui_visible=form.Visible && form.IsHandleCreated,desktop_interactive=DesktopRuntime.Interactive(),
                process_id=Process.GetCurrentProcess().Id,windows_session_id=Process.GetCurrentProcess().SessionId,
                process_start_ticks=Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks,
                potential_unit=potential,current_unit=current,native_directory=Application.StartupPath,required_files=ConfigSummary(),
                notifications=notifications,operator_control=OperatorControl.Snapshot(),control_epoch=OperatorControl.Epoch,
                queue_pending=Priorityqueue.待执行任务数,queue_processing=Priorityqueue.AgentIsBusy,paused=Priorityqueue.已暂停,
                startup_reset=resetState,startup_reset_supported=true,native_output=taskOutput,
                recovery=new {software_quiescent=CanResetAfterPhysicalCheck(),stop_recovery="checked_new_task_only",agent_retry_safe=Priorityqueue.AgentRetrySafe,kind=Priorityqueue.AgentRetrySafe?"analyzer_data_retry":"operator_required"}});
        }
        void Publish(string state,string reason="")
        {
            if(job==null)return;
            var body=Identity();body["state"]=state;body["reason"]=reason;body["source_accepted"]=true;
            body["execution_started"]=executionStarted;body["producer_finished"]=producerFinished;
            body["queue_idle"]=!Priorityqueue.AgentIsBusy && Priorityqueue.待执行任务数==0 && !Priorityqueue.已暂停;
            body["queue_pending"]=Priorityqueue.待执行任务数;body["queue_processing"]=Priorityqueue.AgentIsBusy;
            IO.Write(PathFor("state.json"),body);
            string signature=state+"|"+reason+"|"+producerFinished;
            if(signature!=lastState)
            {lastState=signature;body["source_sequence"]=++sequence;IO.Write(PathFor("events/"+sequence.ToString("D12")+".json"),body);}
        }
        void QueueError(Exception error)
        { if(Active)Console.Error.WriteLine("Native queue requires intervention: "+error.Message); }
        async void Tick(object sender,EventArgs args)
        {
            if(polling)return;polling=true;
            try
            {
                Ready();
                if(StartupResetRunning)return;
                if(TryStartupReset())return;
                if(job!=null)
                {
                    if(!processingControl)await Controls();
                    if(job!=null)Publish(Abandoned?"stop_requested":Priorityqueue.已暂停?"awaiting_operator":phase,Priorityqueue.暂停原因);
                    return;
                }
                if(Abandoned || Priorityqueue.AgentIsBusy || Priorityqueue.已暂停)return;
#if !CONTRACT_FIXTURE
                if(!form.Visible || !DesktopRuntime.Interactive())return;
#endif
                foreach(string directory in Directory.GetDirectories(root).OrderBy(d=>d,StringComparer.Ordinal))
                {
                    string id=Path.GetFileName(directory);if(!System.Text.RegularExpressions.Regex.IsMatch(id,"^[0-9a-f]{32}$"))continue;
                    if(!File.Exists(Path.Combine(directory,"request.json")) || File.Exists(Path.Combine(directory,"accepted.json")) || File.Exists(Path.Combine(directory,"completion.json")))continue;
                    FileStream claim;
                    try{claim=IO.Lock(Path.Combine(directory,"claim.lock"),0);}catch(Fault){continue;}
                    using(claim)
                    {
                        if(File.Exists(Path.Combine(directory,"cancelled.json")))continue;
                        var incoming=IO.Read(Path.Combine(directory,"request.json"));
                        if(IO.Str(incoming,"task_id")!=id || IO.Str(incoming,"machine_id")!=machine || IO.Str(incoming,"gui_session_id")!=session)continue;
                        string dispatch=Path.Combine(directory,"dispatch.json");
                        long requestedEpoch=File.Exists(dispatch)?IO.Num(IO.Read(dispatch),"control_epoch"):-1;
                        if(OperatorControl.HumanHasControl || OperatorControl.StopLatched || requestedEpoch!=OperatorControl.Epoch)
                        {
                            var rejected=new Dictionary<string,object>{{"task_id",id},{"plan_sha256",incoming["plan_sha256"]},{"original_sha256",incoming["original_sha256"]},{"gui_session_id",session},{"evidence",Evidence},{"hardware_verified",false},{"state","cancelled"},{"reason","人工介入使旧请求失效；未执行"},{"all_devices_stopped",false}};
                            IO.Write(Path.Combine(directory,"completion.json"),rejected);continue;
                        }
                        job=id;request=incoming;sequence=0;lastState="";lastCommand="";producerFinished=false;executionStarted=false;phase="source_accepted";
                        // Claim lock serializes cancellation; atomic publication avoids a truncated
                        // accepted record if the GUI exits during the durable write.
                        IO.Write(Path.Combine(directory,"accepted.json"),Identity());
                    }
                    Active=true;Publish("source_accepted");_ = Run();break;
                }
            }
            catch(Exception ex){Console.Error.WriteLine("Bridge: "+ex.Message);}
            finally{polling=false;}
        }
        async Task Controls()
        {
            string path=PathFor("control.json");if(!File.Exists(path))return;
            var command=IO.Read(path);string identity=IO.Str(command,"command_id");if(identity==lastCommand)return;
            if(IO.Str(command,"task_id")!=job || IO.Str(command,"gui_session_id")!=session)return;
            processingControl=true;
            try
            {
                string action=IO.Str(command,"action");bool applied=false;string reason="";
                if(action=="pause"){Priorityqueue.暂停("远程操作员暂停");applied=true;}
                else if(action=="resume")
                {
                    if(OperatorControl.HumanHasControl || OperatorControl.StopLatched || IO.Num(command,"control_epoch",-1)!=OperatorControl.Epoch)reason="现场人工控制优先，旧恢复请求已失效";
                    else {applied=Priorityqueue.恢复(IO.Flag(command,"require_safe_recovery"));if(!applied)reason="当前并未暂停或暂停需要现场人员核对";}
                }
                else if(action=="stop")
                {
                    Abandoned=true;OperatorControl.RemoteStop("远程已请求停止，须现场核对物理设备");Priorityqueue.暂停("已请求停止，须核对物理设备");Priorityqueue.清空队列();
                    // Wake blocked native checks only to observe Abandoned, never to dispatch another action.
                    Priorityqueue.恢复();
                    var returns=new List<bool>();
                    for(int channel=1;channel<=3;channel++)
                        try{returns.Add(await 分析仪控制类.停止并等待Async(channel,1000));}catch{returns.Add(false);}
                    var ack=Identity();ack["command_id"]=identity;ack["action"]=action;ack["applied"]=true;
                    ack["all_devices_stopped"]=false;ack["analyzer_stop_returns"]=returns;ack["scope"]="queue_dispatch_blocked_and_analyzer_stop_attempted";
                    IO.Write(PathFor("control-ack.json"),ack);lastCommand=identity;return;
                }
                else reason="不支持此控制动作";
                var reply=Identity();reply["command_id"]=identity;reply["action"]=action;reply["applied"]=applied;reply["reason"]=reason;reply["all_devices_stopped"]=false;
                IO.Write(PathFor("control-ack.json"),reply);lastCommand=identity;
            }
            finally{processingControl=false;}
        }
        bool TryStartupReset()
        {
            string path=IO.Under(root,"startup-reset-request.json");if(!File.Exists(path))return false;
            var command=IO.Read(path);
            if(IO.Str(command,"gui_session_id")!=session)return false;
            if(resetState!=null)return false; // One durable operation per GUI session.
            resetState=new Dictionary<string,object>{{"operation","startup.reset"},{"operation_id",session},{"gui_session_id",session},{"state","running"},{"evidence",Evidence},{"hardware_verified",false}};
            try
            {
                OperatorControl.RequireRemotePermission();
                if(IO.Num(command,"control_epoch",-1)!=OperatorControl.Epoch)throw new InvalidOperationException("复位申请后人工权限发生变化");
                if(Active || Abandoned || Priorityqueue.AgentIsBusy || Priorityqueue.待执行任务数!=0 || Priorityqueue.已暂停)
                    throw new InvalidOperationException("存在活动、未知或暂停任务，不能启动复位");
                IO.Write(IO.Under(root,"startup-reset/"+session+".json"),resetState);
                StartupResetRunning=true;_ = RunStartupReset();
            }
            catch(Exception ex)
            {resetState["state"]="failed";resetState["reason"]=ex.Message;IO.Write(IO.Under(root,"startup-reset/"+session+".json"),resetState);}
            return true;
        }
        async Task RunStartupReset()
        {
            using(OperatorControl.EnterExecution())
            {
            try
            {
                await form.AgentStartupResetAsync();
                OperatorControl.ThrowIfStopped();
                if(Priorityqueue.已暂停)throw new InvalidOperationException(Priorityqueue.暂停原因);
                resetState["state"]="completed";
            }
            catch(Exception ex)
            {resetState["state"]="failed";resetState["reason"]=ex.Message;OperatorControl.HumanPause("启动复位失败，须现场核对："+ex.Message);}
            finally
            {IO.Write(IO.Under(root,"startup-reset/"+session+".json"),resetState);StartupResetRunning=false;Ready();}
        }
        }
        public static void LocalStartupResetCompleted()
        {
            var bridge=instance;if(bridge==null)return;
            bridge.resetState=new Dictionary<string,object>{{"operation","startup.reset"},{"operation_id",bridge.session},{"gui_session_id",bridge.session},{"state","completed"},{"origin","local_operator"},{"evidence",Evidence},{"hardware_verified",false}};
            IO.Write(IO.Under(bridge.root,"startup-reset/"+bridge.session+".json"),bridge.resetState);
        }
        async Task Run()
        {
            using(OperatorControl.EnterExecution())
            {
            try
            {
                taskOutput=Path.Combine(OutputRoot(),"CV-Agent",job);Directory.CreateDirectory(taskOutput);
                IO.Write(PathFor("output-location.json"),new {task_id=job,native_output=taskOutput,gui_session_id=session});
                lock(recordsLock){curves.Clear();extras.Clear();}
                var batch=IO.Obj(request["batch"]);var serializer=new JavaScriptSerializer();
                var data=serializer.Deserialize<保存数据结构>(IO.Json(batch));
                var order=request.ContainsKey("sample_order")?IO.Arr(request["sample_order"]).Select(Convert.ToString).ToArray():IO.Obj(batch["空瓶字典"]).Keys.ToArray();
                if(order.Length==0)throw new InvalidDataException("整轮没有样品；连接测试请使用device.probe，不启动空整轮");
                foreach(string name in new[]{"点位数据.json","参比分析仪参数.json","多工位加液配置数据.json"})
                {
                    string path=Path.Combine(Application.StartupPath,name);if(!File.Exists(path))throw new FileNotFoundException("缺少本轮原生文件："+name);
                    IO.Parse(File.ReadAllText(path,System.Text.Encoding.UTF8));
                }
                if(File.Exists(PathFor("control.json")) && IO.Str(IO.Read(PathFor("control.json")),"action")=="stop")
                {Abandoned=true;throw new OperationCanceledException("开始前收到停止请求");}
                var ordered=new Dictionary<string,Dictionary<string,string>>();foreach(string position in order)ordered.Add(position,data.空瓶字典[position]);
                Frm主界面.dictionary=ordered;Frm主界面.分析仪参数设置=data.分析仪参数;Frm主界面.单工位参数=data.单工位参数;
                Frm主界面.固体加样仪参数记录.Clear();
                if(data.金属浴参数!=null){金属域.目标温度=data.金属浴参数.目标温度;金属域.目标转数=data.金属浴参数.目标转数;金属域.目标延时=data.金属浴参数.目标延时;}
                phase="enqueuing";Publish(phase);await form.AgentBuildWorkflowAsync();producerFinished=true;
                phase="running";
                while(Priorityqueue.AgentIsBusy || Priorityqueue.待执行任务数!=0 || Priorityqueue.已暂停)
                {if(Abandoned)throw new OperationCanceledException("原生调度已放弃；物理停止范围未知");Publish(Priorityqueue.已暂停?"awaiting_operator":phase,Priorityqueue.暂停原因);await Task.Delay(100);}
                if(Abandoned)throw new OperationCanceledException("已请求停止");
                phase="collecting";Publish(phase);
                List<Dictionary<string,object>> files;
                lock(recordsLock)files=new List<Dictionary<string,object>>(curves);
                foreach(string position in order)
                    foreach(string role in new[]{"sample","reference"})
                    {
                        int count=files.Count(f=>IO.Str(f,"position")==position && IO.Str(f,"role")==role);
                        if(count!=1)
                        {
                            string code=count==0?"EXPORT_RECORD_MISSING":"EXPORT_RECORD_CONFLICT";
                            IO.Write(PathFor("export-validation.json"),new {task_id=job,code=code,position=position,role=role,
                                expected_count=1,actual_count=count,native_output=taskOutput,registered=files});
                            throw new InvalidDataException("本轮缺少唯一的原生导出记录："+position+"/"+role+"；"+code+"，登记数="+count+"；详见 export-validation.json");
                        }
                    }
                foreach(string extra in extras.ToArray())if(File.Exists(extra))
                {
                    string target="extras/"+Guid.NewGuid().ToString("N")+Path.GetExtension(extra);
                    byte[] raw=File.ReadAllBytes(extra);if(raw.Length>20000000)throw new InvalidDataException("日志文件超过限制");IO.Bytes(PathFor(target),raw);
                    files.Add(new Dictionary<string,object>{{"file",target},{"role","native_log"},{"sha256",IO.Hash(raw)},{"original_filename",Path.GetFileName(extra)}});
                }
                var completed=Identity();completed["state"]="completed";completed["producer_finished"]=true;completed["queue_idle"]=true;completed["files"]=files;
                IO.Write(PathFor("completion.json"),completed);
            }
            catch(Exception ex)
            {
                bool physicalUncertain=executionStarted || Priorityqueue.AgentIsBusy || Priorityqueue.待执行任务数!=0;
                if(physicalUncertain){Abandoned=true;if(!OperatorControl.StopLatched)OperatorControl.HumanStop("原生任务失败，须现场核对："+ex.Message);}
                var completed=Identity();completed["state"]=ex is OperationCanceledException?"stopped":"failed";
                completed["reason"]=ex.Message;completed["producer_finished"]=producerFinished;completed["queue_idle"]=false;completed["all_devices_stopped"]=false;
                IO.Write(PathFor("completion.json"),completed);
            }
            finally
            {
                // An in-flight stop owns the identity until its acknowledgements have been written.
                while(processingControl)await Task.Delay(30);
                Active=false;job=null;request=null;taskOutput=null;Ready();
            }
        }
        }
        public static void ActionStarted()
        {OperatorControl.ThrowIfStopped();if(instance!=null && Active)instance.executionStarted=true;}
        static void HumanPause()
        {
            // Ownership was already persisted. Do not pause an empty queue:
            // a future reset would otherwise wait for a nonexistent task.
            if(!Priorityqueue.已暂停 && !CanResetAfterPhysicalCheck())
                Priorityqueue.暂停("现场人员接管并暂停");
        }
        static void HumanStop()
        {
            Abandoned=true;Priorityqueue.暂停("现场停止已锁存；物理停止未全部确认");Priorityqueue.清空队列();Priorityqueue.恢复();
            // Never queue stop behind the running workflow, and do not block the GUI.
            Interlocked.Increment(ref stopCallbacks);
            _=Task.Run(async()=>
            {
                try {
                var calls=Enumerable.Range(1,3).Select(async channel=>
                {try{return await 分析仪控制类.停止并等待Async(channel,1000);}catch{return false;}}).ToArray();
                await Task.WhenAll(calls);
                OperatorControl.RecordNotice("已阻断后续指令；分析仪停止回执="+String.Join(",",calls.Select(t=>t.Result))+"；机械臂、滑台、移液、加样、温控的物理停止尚未确认");
                } finally {Interlocked.Decrement(ref stopCallbacks);}
            });
        }
        bool HasUnresolvedAccepted()
        {
            try {return Directory.GetDirectories(root).Any(d=>File.Exists(Path.Combine(d,"accepted.json")) && !File.Exists(Path.Combine(d,"completion.json")));}
            catch {return true;}
        }
        public static bool CanResetAfterPhysicalCheck()
        {return !Active && !StartupResetRunning && (instance==null || (!instance.processingControl && !instance.HasUnresolvedAccepted())) && Volatile.Read(ref stopCallbacks)==0 && !Priorityqueue.AgentIsBusy && Priorityqueue.待执行任务数==0;}
        public static DialogResult Notify(string text,string caption="",MessageBoxButtons buttons=MessageBoxButtons.OK,MessageBoxIcon icon=MessageBoxIcon.None,MessageBoxDefaultButton defaultButton=MessageBoxDefaultButton.Button1)
        {
            if(!RemoteMode)return MessageBox.Show(text,caption,buttons,icon,defaultButton);
            lock(noticeLock){notices.Add(new {message=text,caption=caption,unix=IO.Now(),during_task=Active});if(notices.Count>20)notices.RemoveAt(0);}
            OperatorControl.RecordNotice(text);
            if(Active && icon!=MessageBoxIcon.Information)Priorityqueue.暂停(text);Console.Error.WriteLine("现场通知："+text);
            return buttons==MessageBoxButtons.OK?DialogResult.OK:DialogResult.Cancel;
        }
        public static DialogResult Notify(IWin32Window owner,string text,string caption,MessageBoxButtons buttons,MessageBoxIcon icon)
        {return RemoteMode?Notify(text,caption,buttons,icon):MessageBox.Show(owner,text,caption,buttons,icon);}
        // Retry only the export of the already captured bytes. Never restart a channel here.
        public static async Task ExportCurveAsync(string position,int channel,int group,string suffix,string path,int attempts,bool retried,string log,object parameters)
        {
            if(RemoteMode && Abandoned)throw new OperationCanceledException("原流程已停止，不能继续导出或执行");OperatorControl.ThrowIfStopped();
            var bridge=instance;if(bridge==null || !Active || bridge.job==null)return;
            string task=bridge.job,expectedHash=null;
            string role=suffix=="参比"?"reference":String.IsNullOrEmpty(suffix) || suffix=="样品"?"sample":"other_curve";
            string receipt=bridge.PathFor("export-recovery-"+group+"-"+channel+"-"+role+".json");
            int fileAttempts=0,consecutiveFailures=0;
            for(;;)
            {
                if(instance!=bridge || !Active || bridge.job!=task || Abandoned)throw new OperationCanceledException("原任务已停止，不能登记到新任务");
                try
                {
                    fileAttempts++;
                    if(expectedHash==null)expectedHash=IO.FileHash(path);
                    RecordCurve(position,channel,group,suffix,path,attempts,retried,log,parameters,expectedHash);
                    IO.Write(receipt,new {task_id=task,state="completed",position=position,role=role,source=Path.GetFullPath(path),
                        sha256=expectedHash,file_attempts=fileAttempts,device_reexecution_required=false});
                    return;
                }
                catch(Exception ex) when ((ex is IOException && !(ex is InvalidDataException)) || ex is UnauthorizedAccessException)
                {
                    consecutiveFailures++;
                    string reason="原生 CSV 已采集，导出登记失败；只修复文件，不重新采集："+position+"/"+role+"；"+ex.Message;
                    try {IO.Write(receipt,new {task_id=task,state=consecutiveFailures<3?"retrying":"awaiting_file_repair",position=position,role=role,
                        source=Path.GetFullPath(path),sha256=expectedHash,file_attempts=fileAttempts,error_type=ex.GetType().Name,error=ex.Message,
                        device_reexecution_required=false});}
                    catch(Exception receiptError){Console.Error.WriteLine(reason+"；无法写入恢复记录："+receiptError.Message);}
                    if(consecutiveFailures<3){await Task.Delay(100*consecutiveFailures);continue;}
                    await Priorityqueue.暂停并等待恢复Async(reason);
                    consecutiveFailures=0;
                }
            }
        }
        public static void RecordCurve(string position,int channel,int group,string suffix,string path,int attempts,bool retried,string log,object parameters,string expectedHash=null)
        {
            if(RemoteMode && Abandoned)throw new OperationCanceledException("原流程已停止，不能继续导出或执行");OperatorControl.ThrowIfStopped();
            var bridge=instance;if(bridge==null || !Active || bridge.job==null)return;
            string absolute=Path.GetFullPath(path),output=bridge.taskOutput.TrimEnd('\\','/')+Path.DirectorySeparatorChar;
            if(!absolute.StartsWith(output,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("导出不在原分析仪输出目录");
            var info=new FileInfo(absolute);if(!info.Exists || info.Length>20000000)throw new InvalidDataException("原生曲线缺失或过大");
            string role=suffix=="参比"?"reference":String.IsNullOrEmpty(suffix) || suffix=="样品"?"sample":"other_curve";
            byte[] raw=File.ReadAllBytes(absolute);string hash=IO.Hash(raw);
            if(expectedHash!=null && hash!=expectedHash)throw new InvalidDataException("EXPORT_SOURCE_CHANGED：等待修复期间原始 CSV 已变化，不能替换本轮采集结果");
            lock(bridge.recordsLock)
            {
                var prior=bridge.curves.FirstOrDefault(r=>IO.Str(r,"position")==position && IO.Str(r,"role")==role && IO.Num(r,"group")==group && IO.Num(r,"channel")==channel);
                string target;
                if(prior!=null)
                {
                    if(IO.Str(prior,"sha256")!=hash)throw new InvalidDataException("同一样品/角色出现不同原生导出，不能自动挑选："+position+"/"+role);
                    target=IO.Str(prior,"file");
                    string existing=bridge.PathFor(target);
                    if(!File.Exists(existing) || IO.FileHash(existing)!=hash)IO.Bytes(existing,raw);
                }
                else
                {
                    target="curves/"+Guid.NewGuid().ToString("N")+".csv";IO.Bytes(bridge.PathFor(target),raw);
                    bridge.curves.Add(new Dictionary<string,object>{{"file",target},{"role",role},{"sha256",hash},{"position",position},{"channel",channel},{"group",group},
                        {"original_filename",Path.GetFileName(path)},{"attempts",attempts},{"retried",retried},{"effective_cv",parameters}});
                }
                if(!String.IsNullOrEmpty(log) && Path.GetFullPath(log).StartsWith(output,StringComparison.OrdinalIgnoreCase))bridge.extras.Add(log);
                string powder=Path.Combine(bridge.taskOutput,position+"固体加粉参数.csv");if(File.Exists(powder))bridge.extras.Add(powder);
                // A retry must flush the durable manifest even when the in-memory entry already exists.
                IO.Write(bridge.PathFor("exports.json"),new {task_id=bridge.job,files=bridge.curves.ToArray(),native_output=bridge.taskOutput});
            }
        }
    }
}
