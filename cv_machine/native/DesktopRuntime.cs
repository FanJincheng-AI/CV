// Shared desktop checks and the device-owner gate. No device SDK is loaded here.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
using System.Text;

namespace CVRemote
{
    public static class DesktopRuntime
    {
        // Only an identity-verified bridge PID may be reused. The unmodified
        // original executable does not participate in DesktopOwner's mutex.
        public static void RequireNoOtherCv(int verifiedOwnerPid=0)
        {
            int self=Process.GetCurrentProcess().Id;
            foreach(var process in Process.GetProcesses())
            using(process)
            {
                string name;int pid;
                try { pid=process.Id;if(pid==self)continue;name=process.ProcessName; }
                catch(InvalidOperationException) { continue; }
                catch(System.ComponentModel.Win32Exception)
                { throw new Fault("CV_PROCESS_CHECK_UNAVAILABLE","无法核对B端运行进程；未启动另一份CV，请核对账号读取权限"); }
                if(!name.StartsWith("自动化CV测试平台",StringComparison.OrdinalIgnoreCase) && !String.Equals(name,"NativeHost",StringComparison.OrdinalIgnoreCase))continue;
                try { if(process.HasExited)continue; }
                catch(InvalidOperationException) { continue; }
                catch(System.ComponentModel.Win32Exception) { }
                if(pid==verifiedOwnerPid)continue;
                throw new Fault("CV_PROCESS_CONFLICT","B端已有原版或未确认身份的CV/NativeHost运行："+name+"，PID="+pid+"。未另开接入版；请先在现场核对原实验；仍在实验时保留运行，实验结束后人工正常退出，再明确连接接入版。当前可继续只读沟通，不会强杀、注入或接管原版进程");
            }
        }
        [StructLayout(LayoutKind.Sequential)] struct UserFlags { public int inherit, reserved, flags; }
        [DllImport("user32.dll")] static extern IntPtr GetProcessWindowStation();
        [DllImport("user32.dll")] static extern bool GetUserObjectInformation(IntPtr h, int index, ref UserFlags flags, int size, out int needed);
        [DllImport("user32.dll")] static extern IntPtr OpenInputDesktop(int flags, bool inherit, uint access);
        [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
        [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="GetUserObjectInformationW")] static extern bool GetObjectName(IntPtr handle,int index,StringBuilder name,int size,out int needed);
        [DllImport("wtsapi32.dll")] static extern bool WTSQuerySessionInformation(IntPtr server, int session, int info, out IntPtr buffer, out int bytes);
        [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr buffer);
        public static bool Interactive()
        {
            if(!Environment.UserInteractive || Process.GetCurrentProcess().SessionId==0)return false;
            var flags=new UserFlags();int needed;
            if(!GetUserObjectInformation(GetProcessWindowStation(),1,ref flags,Marshal.SizeOf(flags),out needed) || (flags.flags & 1)==0)return false;
            IntPtr buffer;int bytes;
            if(!WTSQuerySessionInformation(IntPtr.Zero,Process.GetCurrentProcess().SessionId,8,out buffer,out bytes))return false;
            try { if(bytes<4 || Marshal.ReadInt32(buffer)!=0)return false; } finally { WTSFreeMemory(buffer); }
            // A locked/disconnected desktop cannot satisfy a supervised launch.
            IntPtr desktop=OpenInputDesktop(0,false,0x0100);
            if(desktop==IntPtr.Zero)return false;
            try
            {
                var input=new StringBuilder(256);var own=new StringBuilder(256);
                return GetObjectName(desktop,2,input,512,out needed) && GetObjectName(GetThreadDesktop(GetCurrentThreadId()),2,own,512,out needed) && String.Equals(input.ToString(),own.ToString(),StringComparison.Ordinal);
            }
            finally { CloseDesktop(desktop); }
        }
        public static void RequireInteractive()
        { if(!Interactive())throw new Fault("INTERACTIVE_DESKTOP_REQUIRED","请现场人员登录并解锁B电脑；不会在SSH后台连接设备"); }
    }

    public static class LaunchBinding
    {
        public static void Require(MachineConfig config)
        {
            string marker=System.IO.Path.Combine(config.NativeRoot,".cv-launch.json");
            if(!System.IO.File.Exists(marker))throw new Fault("LAUNCH_SETUP_REQUIRED","当前目录缺少统一启动绑定；请通过当前交付包部署，不启动旧副本");
            var binding=IO.Read(marker);
            Func<string,string,bool> same=(a,b)=>String.Equals(System.IO.Path.GetFullPath(a),System.IO.Path.GetFullPath(b),StringComparison.OrdinalIgnoreCase);
            string entry=IO.Str(binding,"entry");
            if(IO.Str(binding,"schema")!="cv-launch-binding/1" || IO.Str(binding,"release")=="" || IO.Str(binding,"machine_id")!=config.Machine ||
                !same(IO.Str(binding,"machine_config"),config.FilePath) || !same(IO.Str(binding,"application"),config.Application))
                throw new Fault("LAUNCH_IDENTITY_MISMATCH","入口不属于当前生效配置；未回退旧版或另开设备程序");
            string running=Process.GetCurrentProcess().MainModule.FileName;
            if(!same(running,entry) && !same(running,config.Application))throw new Fault("LAUNCH_IDENTITY_MISMATCH","请使用当前安装目录的统一启动入口，不从历史目录启动");
            if(!System.IO.File.Exists(entry) || IO.FileHash(entry)!=IO.Str(binding,"entry_sha256") ||
                !System.IO.File.Exists(config.Application) || IO.FileHash(config.Application)!=IO.Str(binding,"application_sha256"))
                throw new Fault("LAUNCH_VERSION_MISMATCH","启动文件与当前安装版本不一致，未启动；请核对或重新部署同一版本");
        }
    }

    public sealed class DesktopOwner : IDisposable
    {
        // Machine-wide: a second bridge directory or Windows session must not create another device owner.
#if DESKTOP_DEMO
        public const string ProductionScope="Global\\CVRemote.DesktopDemoOwner.v1";
#else
        public const string ProductionScope="Global\\CVRemote.SupervisedDeviceOwner.v1";
#endif
        readonly Mutex mutex;
        readonly EventWaitHandle activate;
        public readonly bool Owns;
        public DesktopOwner(string scope)
        {
            mutex=new Mutex(false,scope);
            try { Owns=mutex.WaitOne(0); } catch(AbandonedMutexException) { Owns=true; }
            try
            {
                activate=new EventWaitHandle(false,EventResetMode.AutoReset,scope+".activate");
                if(!Owns)activate.Set();
            }
            catch { if(Owns)mutex.ReleaseMutex();mutex.Dispose();throw; }
        }
        public bool ActivationRequested() { return activate.WaitOne(0); }
        public static void ActivateExisting()
        {
            try { using(var signal=EventWaitHandle.OpenExisting(ProductionScope+".activate"))signal.Set(); }
            catch(WaitHandleCannotBeOpenedException) { throw new Fault("GUI_OWNER_UNAVAILABLE","现有CV未提供窗口唤起通道，请核对接入版版本"); }
        }
        public void Dispose() { activate.Dispose();if(Owns)mutex.ReleaseMutex();mutex.Dispose(); }
    }
}
