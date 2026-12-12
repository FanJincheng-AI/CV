// B-side authority. A model or SSH request cannot release a local human latch.
using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace CVRemote
{
    public static class OperatorControl
    {
        static readonly object gate=new object();
        static string directory,reason="",notice="",persistenceError="";
        static bool human,stopped;
        static long epoch,generation;
        static readonly AsyncLocal<long?> execution=new AsyncLocal<long?>();
        public static Func<bool> RecoveryReady;
        public static Action RecoveryCleared;
        sealed class ExecutionScope : IDisposable
        {
            readonly long? previous;
            public ExecutionScope(long value){previous=execution.Value;execution.Value=value;}
            public void Dispose(){execution.Value=previous;}
        }
        public static long ExecutionGeneration {get{lock(gate)return execution.Value??generation;}}
        public static IDisposable EnterExecution(){return EnterExecution(ExecutionGeneration);}
        public static IDisposable EnterExecution(long value){return new ExecutionScope(value);}
        public static event Action PauseRequested;
        public static event Action StopRequested;
        public static bool HumanHasControl { get {lock(gate)return human;} }
        public static bool StopLatched { get {lock(gate)return stopped;} }
        public static long Epoch { get {lock(gate)return epoch;} }
        public static void Initialize(string bridge)
        {
            lock(gate)
            {
                string path=Path.GetFullPath(bridge);
                if(directory!=null) {if(directory!=path)throw new Fault("CONTROL_IDENTITY_CHANGED","人工控制状态已绑定另一桥目录");return;}
                directory=path;Directory.CreateDirectory(path);
                var prior=ReadState(path);
                human=IO.Flag(prior,"human_control");stopped=IO.Flag(prior,"stop_latched");epoch=IO.Num(prior,"control_epoch");reason=IO.Str(prior,"reason");
                Persist();
            }
        }
        public static Dictionary<string,object> ReadState(string bridge)
        {
            string path=Path.Combine(bridge,"operator-control.json");
            return File.Exists(path)?IO.Read(path):new Dictionary<string,object>();
        }
        static Dictionary<string,object> State()
        {return new Dictionary<string,object>{{"schema","cv-operator-control/1"},{"human_control",human},{"stop_latched",stopped},{"control_epoch",epoch},{"execution_generation",generation},{"reason",reason},{"notice",notice},{"persistence_error",persistenceError},{"all_devices_stopped",false}};}
        static void Persist()
        {
            if(directory==null)throw new Fault("CONTROL_NOT_INITIALIZED","现场控制尚未初始化");
            try { IO.Write(Path.Combine(directory,"operator-control.json"),State());persistenceError=""; }
            catch(Exception ex) { human=true;stopped=true;generation++;persistenceError="人工状态保存失败："+ex.Message;throw; }
        }
        public static Dictionary<string,object> Snapshot() {lock(gate)return State();}
        public static void HumanTakeover(string why)
        {
            lock(gate) {human=true;epoch++;reason=why;Persist();}
        }
        public static void HumanPause(string why)
        {
            try {lock(gate) {human=true;epoch++;reason=why;Persist();}}
            finally {if(StopLatched)StopRequested?.Invoke();else PauseRequested?.Invoke();}
        }
        public static void HumanStop(string why)
        {
            // Publish the in-memory stop before persistence or device callbacks.
            try {lock(gate) {human=true;stopped=true;epoch++;generation++;reason=why;Persist();}}
            finally {StopRequested?.Invoke();}
        }
        // A remote stop must latch the same device guards as a site stop.
        // Physical stop attempts/acknowledgement remain owned by the bridge caller.
        public static void RemoteStop(string why)
        {lock(gate){human=true;stopped=true;epoch++;generation++;reason=why;Persist();}}
        public static bool ReleaseToAgent()
        {
            lock(gate)
            {
                if(stopped || persistenceError!="")return false;
                human=false;epoch++;reason="现场交还权限；未自动恢复";Persist();return true;
            }
        }
        public static void ClearStopAfterPhysicalCheck()
        {
            lock(gate)
            {
                if(!stopped || RecoveryReady==null || !RecoveryReady())
                    throw new Fault("RECOVERY_NOT_QUIESCENT","旧流程、设备回调或停止回执尚未退出，不能解除停止");
                human=true;epoch++;generation++;reason="现场已核对并解除停止；旧任务保持终止，人工继续持有权限";
                stopped=false;Persist();
                RecoveryCleared?.Invoke();
            }
        }
        public static void RecordNotice(string text) {lock(gate)notice=text;}
        public static void RequireRemotePermission()
        {lock(gate)if(human || stopped || persistenceError!="")throw new Fault("OPERATOR_HAS_CONTROL","现场人员已接管/停止，agent不能开始、恢复或操作设备");}
        public static void ThrowIfStopped()
        {lock(gate)if(stopped || persistenceError!="" || (execution.Value.HasValue && execution.Value.Value!=generation))throw new OperationCanceledException("已停止或属于旧执行代次，禁止后续设备指令");}
    }
}
