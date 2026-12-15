using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;

namespace CVRemote
{
    public sealed class Endpoint
    {
        readonly MachineConfig c;
        Dictionary<string, object> ledger;
        Dictionary<string, object> Jobs { get { return IO.Obj(ledger["jobs"]); } }
        static readonly string[] Terminal = { "completed", "failed", "cancelled", "stopped" };
        public Endpoint(MachineConfig config) { c=config; }
        string Data(string relative) { return IO.Under(c.Root,relative); }
        string Native(string id,string name) { return IO.Under(c.Bridge,id+"/"+name); }
        string JobPath(string id,string name) { return Data("tasks/"+id+"/"+name); }
        public object Init()
        {
            bool exists=File.Exists(Path.Combine(c.Root,"ledger.json"));
            if(!exists && Directory.Exists(c.Root) && Directory.EnumerateFileSystemEntries(c.Root).Any()) throw new Fault("WORKSPACE_NOT_EMPTY","数据目录已有内容但没有身份库，不会自动重建");
            Directory.CreateDirectory(c.Root); Directory.CreateDirectory(c.Bridge);
            using(IO.Lock(Path.Combine(c.Root,"endpoint.lock")))
            {
                if(exists) Load();
                else
                {
                    ledger=new Dictionary<string,object> { {"schema","cv-machine-store/1"},{"machine_id",c.Machine},{"store_id",Guid.NewGuid().ToString("N")},
                        {"sequence",0},{"jobs",new Dictionary<string,object>()},{"events",new object[0]} };
                    Save();
                }
                string bootstrap=IO.Under(c.Bridge,"machine.json");
                var setup=new Dictionary<string,object>{{"schema","cv-gui-bootstrap/1"},{"machine_id",c.Machine},{"store_id",ledger["store_id"]}};
                if(File.Exists(bootstrap) && !IO.Equal(IO.Read(bootstrap),setup)) throw new Fault("BRIDGE_IDENTITY_CHANGED","桥目录已绑定其他机器或执行库");
                IO.Write(bootstrap,setup);
                Directory.CreateDirectory(Data("incoming")); Directory.CreateDirectory(Data("tasks"));
                IO.Write(Data("transfer-identity.json"),new {schema="cv-transfer-identity/1",machine_id=c.Machine,store_id=ledger["store_id"]});
                return new { initialized=true, already_initialized=exists, machine_id=c.Machine,store_id=ledger["store_id"],data_root=c.Root,bridge_root=c.Bridge };
            }
        }
        void Load()
        {
            if(!File.Exists(Data("ledger.json")))throw new Fault("WORKSPACE_NOT_INITIALIZED","请先显式执行init，不会在运行时新建工作区");
            ledger=IO.Read(Data("ledger.json"),64000000);
            if(IO.Str(ledger,"machine_id")!=c.Machine || IO.Str(ledger,"schema")!="cv-machine-store/1")throw new Fault("EXECUTION_STORE_CHANGED","机器或执行库身份不匹配");
        }
        void Save(){IO.Write(Data("ledger.json"),ledger);}
        Dictionary<string,object> Ready()
        {
            string path=IO.Under(c.Bridge,"ready.json");
            if(!File.Exists(path))return new Dictionary<string,object>();
            var r=IO.Read(path);
            double age=IO.Now()-Convert.ToDouble(IO.Get(r,"heartbeat_unix",0));
            if(IO.Str(r,"protocol")!="cv-gui/2" || IO.Str(r,"machine_id")!=c.Machine || IO.Str(r,"store_id")!=IO.Str(ledger,"store_id") ||
                IO.Str(r,"evidence")!=c.Evidence || age < -5 || age>10)return new Dictionary<string,object>();
            try
            {
                using(var process=Process.GetProcessById((int)IO.Num(r,"process_id")))
                    if(process.HasExited || process.SessionId!=IO.Num(r,"windows_session_id") || process.StartTime.ToUniversalTime().Ticks!=IO.Num(r,"process_start_ticks") || !String.Equals(process.MainModule.FileName,c.Application,StringComparison.OrdinalIgnoreCase))return new Dictionary<string,object>();
            }
            catch(ArgumentException) { return new Dictionary<string,object>(); }
            catch(InvalidOperationException) { return new Dictionary<string,object>(); }
            catch(System.ComponentModel.Win32Exception) { return new Dictionary<string,object>(); }
            return r;
        }
        Dictionary<string,object> Health()
        {
            var r=Ready(); bool attached=r.Count!=0;
            bool visible=attached && IO.Flag(r,"gui_visible") && IO.Flag(r,"desktop_interactive");
            return new Dictionary<string,object>{{"machine_id",c.Machine},{"store_id",ledger["store_id"]},
                {"gui_session_id",attached?IO.Str(r,"gui_session_id"):"unattached"},{"connected",attached}, {"backend","v15_gui"},
                {"gui_visible",visible},{"startup_reset_optional",true},
                {"evidence",attached?IO.Str(r,"evidence"):"no_gui_evidence"},{"hardware_verified",false},
                {"execution_enabled",c.ExecutionEnabled},{"execution_ready",attached && (c.Evidence=="contract_fixture" || visible) && c.ExecutionEnabled && !IO.Flag(r,"abandoned")},
                {"gui",r},{"configured_application_exists",File.Exists(c.Application)},
                {"transfer",new { namespace_kind="native_filesystem",data_root=c.Root,incoming_relative="incoming",tasks_relative="tasks",sftp_mapping_verified=false }}};
        }
        void Emit(Dictionary<string,object> job,string state,string reason="")
        {
            long version=IO.Num(job,"state_version")+1; job["state"]=state;job["reason"]=reason;job["state_version"]=version;
            long seq=IO.Num(ledger,"sequence")+1;ledger["sequence"]=seq;
            var events=IO.Arr(ledger["events"]).ToList();
            events.Add(new Dictionary<string,object>{{"event_id",c.Machine+":"+IO.Str(ledger,"store_id")+":"+seq},{"sequence",seq},{"machine_id",c.Machine},{"task_id",job["task_id"]},
                {"state",state},{"state_version",version},{"reason",reason},{"evidence",c.Evidence},{"hardware_verified",false}});ledger["events"]=events.ToArray();
        }
        Dictionary<string,object> Job(string id)
        { object job; if(!Jobs.TryGetValue(id,out job))throw new Fault("TASK_ABSENT","执行库中没有此任务"); return IO.Obj(job); }
        Dictionary<string,object> Snapshot(Dictionary<string,object> job)
            { var value=Health();foreach(var pair in job)if(pair.Key!="request_hash")value[pair.Key]=pair.Value;var gui=IO.Obj(IO.Get(value,"gui",new Dictionary<string,object>()));value["recovery"]=IO.Get(gui,"recovery",new {agent_retry_safe=false,kind="operator_required"});return value; }
        void Sync()
        {
            var ready=Ready();
            // Re-read only missing/unavailable status before persisting an unknown
            // state. Do not replay commands or accept a different GUI identity.
            if(ready.Count==0 && Jobs.Values.Select(IO.Obj).Any(j=>!Terminal.Contains(IO.Str(j,"state"))))
            {
                foreach(int delay in new[]{40,100})
                {
                    System.Threading.Thread.Sleep(delay);
                    ready=Ready();
                    if(ready.Count!=0)break;
                }
            }
            foreach(var raw in Jobs.Values.ToArray())
            {
                var job=IO.Obj(raw);string id=IO.Str(job,"task_id");
                ImportControlAck(job,id);
                if(Terminal.Contains(IO.Str(job,"state")))continue;
                if(File.Exists(Native(id,"accepted.json"))){VerifySource(job,IO.Read(Native(id,"accepted.json")));job["source_accepted"]=true;}
                string events=Native(id,"events");
                if(Directory.Exists(events))
                foreach(string path in Directory.GetFiles(events,"*.json").OrderBy(p=>p,StringComparer.Ordinal))
                {
                    var e=IO.Read(path); long seq=IO.Num(e,"source_sequence"); if(seq<=IO.Num(job,"source_sequence"))continue;
                    VerifySource(job,e);
                    foreach(string field in new[]{"source_accepted","execution_started","producer_finished","queue_idle","queue_pending","queue_processing"})
                        if(e.ContainsKey(field))job[field]=e[field];
                    job["source_sequence"]=seq;Emit(job,IO.Str(e,"state"),IO.Str(e,"reason"));
                }
                string end=Native(id,"completion.json");
                if(File.Exists(end))
                {
                    var done=IO.Read(end);VerifySource(job,done);string state=IO.Str(done,"state");
                    if(state=="completed")
                    {
                        try{Collect(job,done);job["producer_finished"]=true;job["queue_idle"]=true;job.Remove("result_error");job["artifact_retry_only"]=false;Emit(job,"completed");}
                        catch(Exception ex)
                        {
                            bool changed=IO.Str(job,"result_error")!=ex.Message;
                            job["result_error"]=ex.Message;job["artifact_retry_only"]=true;job["native_execution_completed"]=true;
                            if(IO.Str(job,"state")!="awaiting_operator" || changed)Emit(job,"awaiting_operator","原执行已完成，文件封存待修复；只重试文件，不重做实验："+ex.Message);
                        }
                    }
                    else if(new[]{"failed","stopped","cancelled"}.Contains(state))Emit(job,state,IO.Str(done,"reason"));
                    else throw new Fault("SOURCE_PROTOCOL_ERROR","未知完成状态");
                }
                else if(ready.Count==0 || IO.Str(ready,"gui_session_id")!=IO.Str(job,"gui_session_id"))
                { if(IO.Str(job,"state")!="unknown"){if(IO.Flag(job,"source_accepted") && !IO.Flag(job,"execution_started"))job["execution_started"]=null;Emit(job,"unknown","原GUI失联或会话改变，未推断设备已停，不自动重做");} }
                string current=Native(id,"state.json");
                if(File.Exists(current))
                {
                    var observed=IO.Read(current); VerifySource(job,observed);
                    job["queue_pending"]=IO.Get(observed,"queue_pending",0);job["queue_processing"]=IO.Get(observed,"queue_processing",false);
                }
                ImportControlAck(job,id);
            }
        }
        void ImportControlAck(Dictionary<string,object> job,string id)
        {
            string ack=Native(id,"control-ack.json");if(!File.Exists(ack))return;
            var a=IO.Read(ack);VerifySource(job,a);
            if(IO.Str(a,"command_id")==IO.Str(job,"pending_control_id"))
            {job["control_ack"]=a;job.Remove("pending_control");job.Remove("pending_control_id");}
        }
        void VerifySource(Dictionary<string,object> job,Dictionary<string,object> source)
        {
            foreach(string key in new[]{"task_id","plan_sha256","original_sha256","gui_session_id"})
                if(IO.Str(source,key)!=IO.Str(job,key))throw new Fault("SOURCE_IDENTITY_MISMATCH","原生回执身份不匹配："+key);
        }
        Dictionary<string,object> Commit(string id)
        {
            string inbox=Data("incoming/"+id), target=Data("tasks/"+id+"/input");
            foreach(string filename in new[]{"original.json","request.json"})if(!File.Exists(IO.Under(inbox,filename)))throw new Fault("INPUT_MISSING","缺少暂存文件："+filename);
            byte[] original=File.ReadAllBytes(IO.Under(inbox,"original.json"));if(original.Length>2000000)throw new Fault("INPUT_TOO_LARGE","原JSON超过2MB");
            var request=IO.Read(IO.Under(inbox,"request.json")); var batch=IO.Obj(IO.Parse(Encoding.UTF8.GetString(original)));
            ValidateRequest(id,request,batch,IO.Hash(original));
            Directory.CreateDirectory(Path.GetDirectoryName(target));
            using(IO.Lock(JobPath(id,"input.lock")))
            {
                string marker=JobPath(id,"input-ready.json");
                if(File.Exists(marker))
                {
                    var prior=IO.Read(marker);if(IO.Str(prior,"request_hash")!=IO.Hash(Encoding.UTF8.GetBytes(IO.Canon(request))))throw new Fault("IDEMPOTENCY_CONFLICT","原任务已暂存其他输入");
                    return new Dictionary<string,object>{{"task_id",id},{"staged",true},{"execution_started",false}};
                }
                Directory.CreateDirectory(target);
                IO.Bytes(IO.Under(target,"original.json"),original);IO.Write(IO.Under(target,"request.json"),request);
                IO.Write(marker,new {task_id=id,request_hash=IO.Hash(Encoding.UTF8.GetBytes(IO.Canon(request))),original_sha256=IO.Hash(original)});
            }
            return new Dictionary<string,object>{{"task_id",id},{"staged",true},{"execution_started",false}};
        }
        void ValidateRequest(string id,Dictionary<string,object> request,Dictionary<string,object> batch,string rawHash)
        {
            if(IO.Str(request,"protocol")!="cv-machine/1" || IO.Str(request,"task_id")!=id || IO.Str(request,"machine_id")!=c.Machine)throw new Fault("TASK_IDENTITY_MISMATCH","任务身份或协议不匹配");
            if(IO.Str(request,"original_sha256")!=rawHash || !System.Text.RegularExpressions.Regex.IsMatch(IO.Str(request,"plan_sha256"),"^[0-9a-f]{64}$"))throw new Fault("INPUT_CHECKSUM_MISMATCH","输入原件哈希不匹配");
            var fields=new[]{"空瓶字典","分析仪参数","金属浴参数","单工位参数"};
            if(batch.Count!=4 || fields.Any(k=>!batch.ContainsKey(k)) || !IO.Equal(batch,request["batch"]))throw new Fault("SOURCE_FORMAT","需要匹配的原软件四字段JSON，不增加科学审阅");
            IO.Obj(batch["空瓶字典"]);IO.Obj(batch["分析仪参数"]);IO.Obj(batch["单工位参数"]);
            if(batch["金属浴参数"]!=null)IO.Obj(batch["金属浴参数"]);
            if(request.ContainsKey("sample_order"))
            {var order=IO.Arr(request["sample_order"]).Select(Convert.ToString).ToArray();if(order.Distinct().Count()!=order.Length || !new HashSet<string>(order).SetEquals(IO.Obj(batch["空瓶字典"]).Keys))throw new Fault("SOURCE_FORMAT","样品顺序与原JSON内容不匹配");}
            if(String.IsNullOrWhiteSpace(IO.Str(request,"idempotency_key")))throw new Fault("IDEMPOTENCY_KEY_REQUIRED","需要稳定提交键");
        }
        object Submit(Dictionary<string,object> request)
        {
            var resetReady=Ready();
            var reset=IO.Get(resetReady,"startup_reset") as Dictionary<string,object>;
            if(reset!=null && new[]{"pending","running"}.Contains(IO.Str(reset,"state")))throw new Fault("MACHINE_BUSY","启动复位尚未结束，不能开始实验");
            string id=IO.TaskId(IO.Get(request,"task_id"));string input=JobPath(id,"input/request.json");
            if(!File.Exists(JobPath(id,"input-ready.json")))throw new Fault("INPUT_NOT_STAGED","输入尚未完成暂存");
            var staged=IO.Read(input);if(IO.Canon(request)!=IO.Canon(staged))throw new Fault("IDEMPOTENCY_CONFLICT","开始请求与暂存输入不同");
            byte[] original=File.ReadAllBytes(JobPath(id,"input/original.json"));ValidateRequest(id,request,IO.Obj(IO.Parse(Encoding.UTF8.GetString(original))),IO.Hash(original));
            string fingerprint=IO.Hash(Encoding.UTF8.GetBytes(IO.Canon(request)));
            if(Jobs.ContainsKey(id))
            {var existing=Job(id);if(IO.Str(existing,"request_hash")!=fingerprint)throw new Fault("IDEMPOTENCY_CONFLICT","同一任务已绑定其他请求");if(IO.Str(existing,"state")=="submission_pending")Handoff(existing,request);return Snapshot(existing);}
            if(Jobs.Values.Select(IO.Obj).Any(j=>IO.Str(j,"idempotency_key")==IO.Str(request,"idempotency_key")))throw new Fault("IDEMPOTENCY_CONFLICT","该提交键已绑定另一任务号");
            // A reset is optional. A recorded reset is never optional once requested:
            // check both the durable pending receipt and the GUI heartbeat.
            if(IO.Flag(resetReady,"startup_reset_supported"))
            {
                string session=IO.Str(resetReady,"gui_session_id");
                string resetPath=IO.Under(c.Bridge,"startup-reset/"+session+".json");
                var durable=File.Exists(resetPath)?IO.Read(resetPath):null;
                foreach(var receipt in new[]{reset,durable})
                    if(receipt!=null && (IO.Str(receipt,"state")!="completed" ||
                                         IO.Str(receipt,"gui_session_id")!=session))
                        throw new Fault("RESET_STATUS_UNKNOWN","复位尚未完成或回执不匹配，请核对当前会话");
            }
            if(Jobs.Values.Select(IO.Obj).Any(j=>!Terminal.Contains(IO.Str(j,"state"))))throw new Fault("MACHINE_BUSY","已有活动、待封存或未知任务");
            if(!c.ExecutionEnabled)throw new Fault("EXECUTION_DISABLED","部署配置尚未启用执行；诊断与暂存仍可使用");
            var ready=Ready();if(ready.Count==0)throw new Fault("SOURCE_GUI_NOT_READY","同GUI接入未就绪，未启动实验");
            if(c.Evidence!="contract_fixture" && (!IO.Flag(ready,"gui_visible") || !IO.Flag(ready,"desktop_interactive")))throw new Fault("GUI_NOT_VISIBLE","现场CV不可见或桌面未就绪，未启动实验");
            if(IO.Flag(ready,"abandoned"))throw new Fault("SOURCE_RECONCILIATION_REQUIRED","原GUI有未核对任务，不能自动续做");
            RequireRemoteControl(ready);
            if(IO.Str(ready,"potential_unit")!=c.Potential || IO.Str(ready,"current_unit")!=c.Current)throw new Fault("GUI_UNITS_CHANGED","单位配置与当前GUI会话不同，请先核对并重启接入会话");
            if(IO.Str(request,"gui_session_id")!=IO.Str(ready,"gui_session_id"))throw new Fault("GUI_SESSION_CHANGED","目标GUI会话改变，请核对原任务");
            c.Units();
            var job=new Dictionary<string,object>{{"task_id",id},{"request_hash",fingerprint},{"state_version",0},{"source_sequence",0},
                {"source_accepted",false},{"execution_started",false},{"all_devices_stopped",false},{"control_epoch",IO.Num(ready,"control_epoch")}};
            foreach(string key in new[]{"idempotency_key","plan_sha256","original_sha256","gui_session_id"})job[key]=request[key];
            Jobs[id]=job;Emit(job,"submission_pending");Save();Handoff(job,request);return Snapshot(job);
        }
        void Handoff(Dictionary<string,object> job,Dictionary<string,object> request)
        {
            string id=IO.Str(job,"task_id");Directory.CreateDirectory(Native(id,"events"));
            using(IO.Lock(Native(id,"claim.lock")))
            {
                string target=Native(id,"request.json");
                if(File.Exists(target) && IO.Canon(IO.Read(target))!=IO.Canon(request))throw new Fault("IDEMPOTENCY_CONFLICT","原生任务输入已经不同");
                if(!File.Exists(target))
                {IO.Write(Native(id,"dispatch.json"),new {control_epoch=IO.Num(job,"control_epoch")});IO.Write(target,request);}
            }
            if(IO.Str(job,"state")=="submission_pending")Emit(job,"queued","请求已持久提交给同GUI，尚待原生认领");
        }
        object Control(string id,string action,object expected,bool requireSafeRecovery=false)
        {
            var job=Job(id);
            if(expected!=null && Convert.ToInt64(expected)!=IO.Num(job,"state_version"))throw new Fault("STATE_CONFLICT","状态已变化，请重新查询");
            if(Terminal.Contains(IO.Str(job,"state")))return Snapshot(job);
            if(action=="resume" && IO.Flag(job,"artifact_retry_only"))throw new Fault("ARTIFACT_REPAIR_REQUIRED","原生执行已完成，仅修复文件，不恢复或重做设备任务");
            if(action=="cancel")
            {
                using(IO.Lock(Native(id,"claim.lock")))
                {
                    if(File.Exists(Native(id,"accepted.json")))throw new Fault("ALREADY_DISPATCHED","原GUI已认领，请明确请求停止");
                    IO.Write(Native(id,"cancelled.json"),new {task_id=id});Emit(job,"cancelled","未派发任务已取消");return Snapshot(job);
                }
            }
            var ready=Ready();if(ready.Count==0 || IO.Str(ready,"gui_session_id")!=IO.Str(job,"gui_session_id"))throw new Fault("SOURCE_GUI_NOT_READY","原GUI会话不可达，不能确认控制结果");
            if(action=="resume")RequireRemoteControl(ready);
            if(requireSafeRecovery && !IO.Flag(IO.Obj(IO.Get(ready,"recovery",new Dictionary<string,object>())),"agent_retry_safe"))
                throw new Fault("RECOVERY_REQUIRES_OPERATOR","原任务没有可安全重试证据，不能自动继续");
            if(IO.Str(job,"pending_control")!="")throw new Fault("CONTROL_PENDING","上个控制请求待确认，请查询原任务");
            string command=Guid.NewGuid().ToString("N");job["pending_control"]=action;job["pending_control_id"]=command;
            Save();IO.Write(Native(id,"control.json"),new {task_id=id,command_id=command,action=action,gui_session_id=job["gui_session_id"],control_epoch=IO.Num(ready,"control_epoch"),require_safe_recovery=requireSafeRecovery});
            Emit(job,action=="stop"?"stop_requested":IO.Str(job,"state"),"已请求"+action+"，等待原生回执");return Snapshot(job);
        }
        void RequireRemoteControl(Dictionary<string,object> ready)
        {
            var persisted=OperatorControl.ReadState(c.Bridge);
            var live=IO.Obj(IO.Get(ready,"operator_control",new Dictionary<string,object>()));
            if(c.Evidence!="contract_fixture" && persisted.Count==0)throw new Fault("CONTROL_PROTOCOL_UNAVAILABLE","请更新B端现场控制模块");
            if(IO.Flag(persisted,"human_control") || IO.Flag(persisted,"stop_latched") || IO.Flag(live,"human_control") || IO.Flag(live,"stop_latched"))throw new Fault("OPERATOR_HAS_CONTROL","B端现场人员已接管/停止，agent不能恢复或开始设备动作");
        }
        void Collect(Dictionary<string,object> job,Dictionary<string,object> done)
        {
            string id=IO.Str(job,"task_id");
            if(File.Exists(JobPath(id,"output/manifest.json")))
            {
                var prior=IO.Read(JobPath(id,"output/manifest.json"));
                if(IO.Str(prior,"task_id")!=id || IO.Str(prior,"plan_sha256")!=IO.Str(job,"plan_sha256") || IO.Str(prior,"source_receipt_sha256")!=IO.Hash(Encoding.UTF8.GetBytes(IO.Canon(done))))throw new Fault("MANIFEST_CHANGED","已有封存清单来源不同");
                foreach(var raw in IO.Arr(prior["artifacts"]))
                {var a=IO.Obj(raw);string file=IO.Under(JobPath(id,"output"),IO.Str(a,"path"));if(IO.FileHash(file)!=IO.Str(a,"sha256") || new FileInfo(file).Length!=IO.Num(a,"size"))throw new Fault("ARTIFACT_CHECKSUM_MISMATCH","封存文件损坏");}
                job["manifest_sha256"]=IO.FileHash(JobPath(id,"output/manifest.json"));return;
            }
            if(!IO.Flag(done,"producer_finished") || !IO.Flag(done,"queue_idle"))throw new Fault("RESULT_INCOMPLETE","生产者或队列未结束");
            var request=IO.Read(JobPath(id,"input/request.json"));var batch=IO.Obj(request["batch"]);var samples=IO.Obj(batch["空瓶字典"]);
            var artifacts=new List<object>();var measurements=new List<object>();var references=new List<object>();var keys=new HashSet<string>();long total=0;
            string output=JobPath(id,"output");Directory.CreateDirectory(output);int index=0;
            foreach(object value in IO.Arr(done["files"]))
            {
                var source=IO.Obj(value);string relative=IO.Str(source,"file"), role=IO.Str(source,"role");string path=IO.Under(IO.Under(c.Bridge,id),relative);
                long size=new FileInfo(path).Length;total+=size;if(size>20000000 || total>64000000)throw new Fault("RESULT_TOO_LARGE","结果超过传输大小限制");
                if(IO.FileHash(path)!=IO.Str(source,"sha256"))throw new Fault("ARTIFACT_CHECKSUM_MISMATCH","原生导出文件已变化");
                string filename="artifact-"+(++index)+(role=="sample" || role=="reference"?".csv":Path.GetExtension(path));
                IO.Bytes(IO.Under(output,filename),File.ReadAllBytes(path));
                var item=new Dictionary<string,object>{{"artifact_id",filename},{"path",filename},{"role",role},{"size",size},{"sha256",IO.Str(source,"sha256")},
                    {"original_filename",IO.Str(source,"original_filename")}};artifacts.Add(item);
                if(role=="sample" || role=="reference")
                {
                    string position=IO.Str(source,"position");int channel=(int)IO.Num(source,"channel"),group=(int)IO.Num(source,"group");
                    if(!samples.ContainsKey(position) || channel<1 || channel>3 || group<1 || !keys.Add(role+":"+position))throw new Fault("RESULT_IDENTITY_MISMATCH","曲线样品/通道/角色不一致");
                    var curve=new Dictionary<string,object>{{"position",position},{"channel",channel},{"group",group},{"file",filename},{"sha256",IO.Str(source,"sha256")},
                        {"potential_unit",c.Potential},{"current_unit",c.Current},{"submitted_cv",role=="sample"?IO.Obj(batch["分析仪参数"])[position]:IO.Get(source,"effective_cv")},
                        {"effective_cv",IO.Get(source,"effective_cv")}};
                    if(role=="sample")measurements.Add(curve);else references.Add(curve);
                    item["position"]=position;item["channel"]=channel;item["potential_unit"]=c.Potential;item["current_unit"]=c.Current;
                }
            }
            if(samples.Count==0 || samples.Keys.Any(p=>!keys.Contains("sample:"+p) || !keys.Contains("reference:"+p)))throw new Fault("RESULT_INCOMPLETE","缺少本轮样品或参比曲线");
            foreach(var sample in measurements.Select(IO.Obj))
            {
                var reference=references.Select(IO.Obj).Single(r=>IO.Str(r,"position")==IO.Str(sample,"position"));
                if(IO.Num(sample,"channel")!=IO.Num(reference,"channel") || IO.Num(sample,"group")!=IO.Num(reference,"group"))throw new Fault("RESULT_IDENTITY_MISMATCH","同一样品的样品/参比通道或分组不一致");
            }
            Action<string,string,object> add=(name,role,body)=>{string file=IO.Under(output,name);IO.Write(file,body);artifacts.Add(new{artifact_id=name,path=name,role=role,size=new FileInfo(file).Length,sha256=IO.FileHash(file)});};
            add("results.json","execution",new{schema="cv-execution/1",job_id=id,plan_sha256=job["plan_sha256"],status="completed",evidence=c.Evidence,hardware_verified=false,measurements=measurements,reference_measurements=references});
            add("receipt.json","receipt",done);
            IO.Write(IO.Under(output,"manifest.json"),new{schema="cv-artifacts/1",machine_id=c.Machine,task_id=id,plan_sha256=job["plan_sha256"],@sealed=true,evidence=c.Evidence,hardware_verified=false,
                source_receipt_sha256=IO.Hash(Encoding.UTF8.GetBytes(IO.Canon(done))),artifacts=artifacts});
            job["manifest_sha256"]=IO.FileHash(IO.Under(output,"manifest.json"));
        }
        Dictionary<string,object> Manifest(string id)
        {
            var job=Job(id);if(IO.Str(job,"state")!="completed")throw new Fault("RESULT_NOT_READY","本轮结果尚未封存完成");
            string path=JobPath(id,"output/manifest.json");if(IO.FileHash(path)!=IO.Str(job,"manifest_sha256"))throw new Fault("MANIFEST_CHANGED","封存清单已变化");return IO.Read(path);
        }
        object ResolveArtifact(string id,string artifact)
        {
            var manifest=Manifest(id);var item=IO.Arr(manifest["artifacts"]).Select(IO.Obj).FirstOrDefault(v=>IO.Str(v,"artifact_id")==artifact);
            if(item==null)throw new Fault("ARTIFACT_NOT_FOUND","该任务没有此文件引用");
            string relative="tasks/"+id+"/output/"+IO.Str(item,"path"),path=Data(relative);
            if(new FileInfo(path).Length!=IO.Num(item,"size") || IO.FileHash(path)!=IO.Str(item,"sha256"))throw new Fault("ARTIFACT_CHECKSUM_MISMATCH","封存文件损坏，只补传或修复文件，不重新实验");
            return new {task_id=id,artifact_id=artifact,relative_path=relative,size=item["size"],sha256=item["sha256"]};
        }
        Dictionary<string,object> VisibleConnection(Dictionary<string,object> health,bool reused)
        {
            if(!IO.Flag(health,"gui_visible"))throw new Fault("GUI_NOT_VISIBLE","CV已连接但未证明在可操作桌面显示；不会再创建第二个设备实例，请现场核对旧进程与会话");
            DesktopOwner.ActivateExisting();
            health["already_running"]=reused;health["execution_started"]=false;health["experiment_started_by_connect"]=false;
            return health;
        }
        public object Launch(bool desktop=false)
        {
            if(desktop)DesktopRuntime.RequireInteractive();
            if(!Directory.Exists(c.Root))throw new Fault("WORKSPACE_NOT_INITIALIZED","请先执行init");
            // Scheduled desktop-launch must not acquire its caller's launch lock.
            if(desktop)return LaunchCore(true);
            try {using(IO.Lock(Data("launch.lock"),1000))return LaunchCore(false);}
            catch(Fault ex) {if(ex.Code=="STORE_BUSY")throw new Fault("CV_LAUNCH_IN_PROGRESS","CV启动或原实例核对正在处理；未另开程序。请使用原窗口或稍后查询同一实例");throw;}
        }
        object LaunchCore(bool desktop)
        {
            var h=IO.Obj(Call("application.status",new Dictionary<string,object>()));
            DesktopRuntime.RequireNoOtherCv((int)IO.Num(IO.Obj(h["gui"]),"process_id"));
            LaunchBinding.Require(c);
            if(IO.Flag(h,"connected"))return VisibleConnection(h,true);
            if(!File.Exists(c.Application) || !Directory.Exists(c.NativeRoot))throw new Fault("APPLICATION_NOT_CONFIGURED","请配置原仪器运行目录与接入版程序路径");
            c.Units();
            using(IO.Lock(Data("endpoint.lock")))
            {
                Load();
                if(Jobs.Values.Select(IO.Obj).Any(j=>!Terminal.Contains(IO.Str(j,"state"))))throw new Fault("TASK_RECONCILIATION_REQUIRED","原GUI失联且仍有未完成或未知任务，先核对原设备，不会自动重启续跑");
            }
            if(desktop || (c.DesktopTask=="" && DesktopRuntime.Interactive()))
            {
                DesktopRuntime.RequireInteractive();
                string sidecar=c.Application+".remote.json";
                if(!File.Exists(sidecar) || !String.Equals(IO.Str(IO.Read(sidecar),"machine_config"),c.FilePath,StringComparison.OrdinalIgnoreCase))throw new Fault("DESKTOP_SETUP_REQUIRED","请先安装同一配置的桌面接入入口");
                Process.Start(new ProcessStartInfo(c.Application){WorkingDirectory=c.NativeRoot,UseShellExecute=true});
            }
            else
            {
                if(c.DesktopTask=="")throw new Fault("DESKTOP_SETUP_REQUIRED","尚未安装B电脑桌面启动任务；SSH不会直接启动后台设备进程");
                var start=new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"schtasks.exe"),"/Run /TN \""+c.DesktopTask+"\"") {UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
                using(var process=Process.Start(start))
                {
                    var output=process.StandardOutput.ReadToEndAsync();var error=process.StandardError.ReadToEndAsync();
                    if(!process.WaitForExit(5000))throw new Fault("DESKTOP_LAUNCH_PENDING","桌面启动请求尚未确认，请查询原实例，不重复启动");
                    if(process.ExitCode!=0)throw new Fault("DESKTOP_LAUNCH_FAILED","无法运行已配置的桌面任务，请核对任务、现场登录和SSH账号权限");
                }
            }
            var deadline=DateTime.UtcNow.AddSeconds(20);
            do
            {
                h=IO.Obj(Call("application.status",new Dictionary<string,object>()));
                if(IO.Flag(h,"connected"))return VisibleConnection(h,false);
                System.Threading.Thread.Sleep(200);
            }while(DateTime.UtcNow<deadline);
            throw new Fault("DESKTOP_LAUNCH_UNCONFIRMED","未确认现场可见CV；请现场登录并解锁、检查任务历史和CV窗口，不会转为后台执行或开始实验");
        }
        object StartupReset(Dictionary<string,object> arguments)
        {
            if(arguments.Count!=0)throw new Fault("INVALID_ARGUMENTS","启动复位只执行固定原生流程，不接受额外指令");
            var ready=Ready();
            if(ready.Count==0 || !IO.Flag(ready,"startup_reset_supported"))throw new Fault("OPERATION_UNAVAILABLE","未连接支持启动复位的同一CV实例");
            string session=IO.Str(ready,"gui_session_id"),statePath=IO.Under(c.Bridge,"startup-reset/"+session+".json");
            if(File.Exists(statePath))return IO.Read(statePath);
            if(!c.ExecutionEnabled)throw new Fault("EXECUTION_DISABLED","配置未允许设备动作");
            var permission=OperatorControl.ReadState(c.Bridge);
            if(IO.Flag(permission,"human_control") || IO.Flag(permission,"stop_latched"))throw new Fault("OPERATOR_HAS_CONTROL","现场人员已接管或停止");
            if(IO.Flag(ready,"abandoned") || IO.Flag(ready,"queue_processing") || IO.Flag(ready,"paused") || IO.Num(ready,"queue_pending")!=0 || !String.IsNullOrEmpty(IO.Str(ready,"active_task")) || Jobs.Values.Select(IO.Obj).Any(j=>!Terminal.Contains(IO.Str(j,"state"))))
                throw new Fault("MACHINE_BUSY","已有活动、未知或暂停任务；启动复位不能干扰原任务");
            var pending=new {operation="startup.reset",operation_id=session,gui_session_id=session,state="pending",evidence=c.Evidence,hardware_verified=false};
            IO.Write(statePath,pending);
            IO.Write(IO.Under(c.Bridge,"startup-reset-request.json"),new {gui_session_id=session,control_epoch=IO.Num(permission,"control_epoch")});
            return pending;
        }
        public object Call(string operation,Dictionary<string,object> args)
        {
            if(operation=="application.connect")
            {if(args.Count!=0)throw new Fault("INVALID_ARGUMENTS","连接不接受额外参数");return Launch();}
            if(!Directory.Exists(c.Root))throw new Fault("WORKSPACE_NOT_INITIALIZED","请先执行init");
            using(IO.Lock(Data("endpoint.lock")))
            {
                Load();Sync();Save();object result;
                if(operation=="application.status")result=Health();
                else if(operation=="application.capabilities")result=new {machine_id=c.Machine,operations=new[]{"full_batch","status","pause","resume","cancel","stop"},device_operations=new[]{"device.probe","startup.reset"},all_devices_stop_supported=false};
                else if(operation=="input.commit")result=Commit(IO.TaskId(IO.Get(args,"task_id")));
                else if(operation=="experiment.start")result=Submit(IO.Obj(args["request"]));
                else if(operation=="experiment.status")result=Snapshot(Job(IO.TaskId(IO.Get(args,"task_id"))));
                else if(new[]{"experiment.pause","experiment.resume","experiment.cancel","experiment.stop"}.Contains(operation))result=Control(IO.TaskId(IO.Get(args,"task_id")),operation.Split('.')[1],IO.Get(args,"expected_version"),IO.Flag(args,"require_safe_recovery"));
                else if(operation=="events.read")
                {long after=IO.Num(args,"after");if(after<0)throw new Fault("INVALID_CURSOR","游标不能为负");var events=IO.Arr(ledger["events"]).Select(IO.Obj).Where(e=>IO.Num(e,"sequence")>after).Take(100).ToArray();result=new{machine_id=c.Machine,store_id=ledger["store_id"],events=events,next_cursor=events.Length>0?IO.Num(events.Last(),"sequence"):after};}
                else if(operation=="artifact.list")result=Manifest(IO.TaskId(IO.Get(args,"task_id")));
                else if(operation=="artifact.resolve")result=ResolveArtifact(IO.TaskId(IO.Get(args,"task_id")),IO.Str(args,"artifact_id"));
                else if(operation=="application.invoke")
                {
                    if(IO.Str(args,"operation")=="startup.reset")result=StartupReset(IO.Obj(IO.Get(args,"arguments",new Dictionary<string,object>())));
                    else {if(IO.Str(args,"operation")!="device.probe" || IO.Obj(IO.Get(args,"arguments",new Dictionary<string,object>())).Count!=0)throw new Fault("OPERATION_UNAVAILABLE","只支持具名探测和启动复位，不提供任意设备命令");result=Health();}
                }
                else throw new Fault("UNKNOWN_OPERATION","未定义的业务操作");
                Save();return result;
            }
        }
    }
    public static class Entry
    {
        // This process accepts exactly one RPC. A disconnected client may leave
        // stdin open forever. Only read here, never dispatch on the reader thread.
        const int RpcInputTimeoutMs = 8000;
        static string ReadRpcInput()
        {
            var text = new StringBuilder();
            Exception failure = null;
            var reader = new Thread(() =>
            {
                try
                {
                    int ch;
                    while ((ch = Console.Read()) != -1 && ch != '\n')
                    {
                        if (text.Length >= 2000000) throw new Fault("MESSAGE_TOO_LARGE", "请求过大");
                        text.Append((char)ch);
                    }
                }
                catch (Exception ex) { failure = ex; }
            }) { IsBackground = true };
            reader.Start();
            if (!reader.Join(RpcInputTimeoutMs))
                throw new Fault("RPC_INPUT_TIMEOUT", "8 秒内未收完整请求，本次未执行任何操作。请检查连接。");
            if (failure != null) throw failure;
            if (text.Length == 0) throw new Fault("RPC_INPUT_EMPTY", "请求为空，本次未执行任何操作。");
            return text.ToString();
        }

        public static int Main(string[] args)
        {
            Console.InputEncoding=new UTF8Encoding(false);Console.OutputEncoding=new UTF8Encoding(false);
            string machine="unconfigured";
            try
            {
                if(args.Length!=3 || args[0]!="--config")throw new Fault("USAGE","用法：CVEntry.exe --config <绝对配置路径> init|check|rpc|launch|desktop-launch");
                var config=new MachineConfig(args[1]);machine=config.Machine;var endpoint=new Endpoint(config);object result;
                if(args[2]=="init")result=endpoint.Init();
                else if(args[2]=="check")result=endpoint.Call("application.status",new Dictionary<string,object>());
                else if(args[2]=="launch")result=endpoint.Launch();
                else if(args[2]=="desktop-launch")result=endpoint.Launch(true);
                else if(args[2]=="rpc")
                {
                    var request=IO.Obj(IO.Parse(ReadRpcInput()));if(request.Keys.Any(k=>k!="operation" && k!="arguments"))throw new Fault("INVALID_ARGUMENTS","请求只允许operation与arguments");
                    result=endpoint.Call(IO.Str(request,"operation"),IO.Obj(IO.Get(request,"arguments",new Dictionary<string,object>())));
                }
                else throw new Fault("USAGE","未知入口命令");
                Console.WriteLine(IO.Json(new{protocol="cv-machine/1",machine_id=machine,ok=true,data=result}));return 0;
            }
            catch(Exception ex)
            {var fault=ex as Fault;Console.WriteLine(IO.Json(new{protocol="cv-machine/1",machine_id=machine,ok=false,error=new{code=fault!=null?fault.Code:"LOCAL_OPERATION_FAILED",message=ex.Message}}));return 2;}
        }
    }
}
