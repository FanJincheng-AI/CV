// Shared by the console entry and the same-process V15 bridge. No vendor dependencies.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace CVRemote
{
    public sealed class Fault : Exception
    {
        public readonly string Code;
        public Fault(string code, string message) : base(message) { Code = code; }
    }
    public static class IO
    {
        public static Dictionary<string, object> Obj(object value)
        { var result = value as Dictionary<string, object>; if (result == null) throw new Fault("INVALID_OBJECT", "需要JSON对象"); return result; }
        public static object[] Arr(object value)
        { if (value is string || !(value is IEnumerable)) throw new Fault("INVALID_ARRAY", "需要JSON数组"); return ((IEnumerable)value).Cast<object>().ToArray(); }
        public static object Get(Dictionary<string, object> value, string key, object fallback = null)
        { object found; return value.TryGetValue(key, out found) ? found : fallback; }
        public static string Str(Dictionary<string, object> value, string key, string fallback = "")
        { return Convert.ToString(Get(value, key, fallback), CultureInfo.InvariantCulture); }
        public static bool Flag(Dictionary<string, object> value, string key)
        { return Get(value, key) is bool && (bool)value[key]; }
        public static long Num(Dictionary<string, object> value, string key, long fallback = 0)
        { return Get(value, key) == null ? fallback : Convert.ToInt64(value[key], CultureInfo.InvariantCulture); }
        static JavaScriptSerializer Serializer(int maximum)
        { return new JavaScriptSerializer { MaxJsonLength = maximum, RecursionLimit = 64 }; }
        public static string Json(object value) { return Serializer(64000000).Serialize(value); }
        public static object Parse(string text, int maximum = 2000000)
        { if (text.Length > maximum) throw new Fault("MESSAGE_TOO_LARGE", "JSON超过限制"); return Serializer(maximum).DeserializeObject(text.TrimStart('\uFEFF')); }
        public static Dictionary<string, object> Read(string path, int maximum = 2000000)
        {
            // Atomic replacement must be compatible with an overlapping reader on Windows.
            // Retry only a sharing violation while opening a local snapshot, never a command.
            for(int attempt=0;;attempt++)
            try
            {
                using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                {
                    if(file.Length>maximum*3L)throw new Fault("FILE_TOO_LARGE","JSON文件过大");
                    using(var reader=new StreamReader(file,Encoding.UTF8))return Obj(Parse(reader.ReadToEnd(),maximum));
                }
            }
            catch(IOException ex)
            {int code=ex.HResult & 0xffff;if((code!=2 && code!=3 && code!=32 && code!=33) || attempt>=25)throw;Thread.Sleep(10);}
        }
        public static double Now() { return (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds; }
        public static string Hash(byte[] bytes)
        { using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant(); }
        public static string FileHash(string path) { using (var sha = SHA256.Create()) using (var file = File.OpenRead(path)) return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant(); }
        static object Sort(object value)
        {
            var map = value as Dictionary<string, object>;
            if (map != null) return new SortedDictionary<string, object>(map.ToDictionary(pair => pair.Key, pair => Sort(pair.Value)), StringComparer.Ordinal);
            if (!(value is string) && value is IEnumerable) return ((IEnumerable)value).Cast<object>().Select(Sort).ToArray();
            return value;
        }
        public static string Canon(object value) { return Json(Sort(value)); }
        public static bool Equal(object left, object right)
        {
            var a = left as Dictionary<string, object>; var b = right as Dictionary<string, object>;
            if (a != null || b != null) return a != null && b != null && a.Count == b.Count && a.All(p => b.ContainsKey(p.Key) && Equal(p.Value,b[p.Key]));
            if (!(left is string) && left is IEnumerable && !(right is string) && right is IEnumerable)
            { var aa=Arr(left); var bb=Arr(right); return aa.Length == bb.Length && aa.Zip(bb, Equal).All(v=>v); }
            if (left is IConvertible && right is IConvertible && !(left is string) && !(right is string) && !(left is bool) && !(right is bool))
                return Convert.ToDecimal(left) == Convert.ToDecimal(right);
            return Object.Equals(left,right);
        }
        public static string TaskId(object value)
        { string id = Convert.ToString(value); if (!System.Text.RegularExpressions.Regex.IsMatch(id ?? "", "^[0-9a-f]{32}$")) throw new Fault("INVALID_TASK", "任务号必须为32位小写十六进制"); return id; }
        public static string Under(string root, string relative)
        {
            if (String.IsNullOrEmpty(relative) || Path.IsPathRooted(relative) || relative.Contains(":") || relative.Split('/', '\\').Any(p=>p==".." || p=="." || p.Length==0))
                throw new Fault("PATH_NOT_ALLOWED", "文件引用必须在指定目录内");
            string target = Path.GetFullPath(Path.Combine(root, relative.Replace('/',Path.DirectorySeparatorChar)));
            if (!target.StartsWith(Path.GetFullPath(root).TrimEnd('\\','/') + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new Fault("PATH_NOT_ALLOWED", "文件路径越界");
            string current = target;
            while (current.Length > Path.GetFullPath(root).Length)
            {
                // A state file can be atomically replaced between Exists and
                // GetAttributes. Missing components are valid for paths being
                // created; inspect each existing ancestor without that race.
                try
                {if((File.GetAttributes(current) & FileAttributes.ReparsePoint)!=0)throw new Fault("PATH_NOT_ALLOWED","任务路径不允许重解析点");}
                catch(FileNotFoundException){}
                catch(DirectoryNotFoundException){}
                current = Path.GetDirectoryName(current);
            }
            return target;
        }
        public static FileStream Lock(string path, int milliseconds = 5000)
        {
            DateTime deadline = DateTime.UtcNow.AddMilliseconds(milliseconds);
            while (true)
            {
                try { return new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None); }
                catch (IOException) { if (DateTime.UtcNow >= deadline) throw new Fault("STORE_BUSY", "同一任务或执行库正在处理，请查询原任务"); Thread.Sleep(20); }
            }
        }
        public static void Bytes(string path, byte[] data)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temp = path + "." + Guid.NewGuid().ToString("N") + ".part";
            using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { file.Write(data,0,data.Length); file.Flush(true); }
            try
            {
                for (int attempt=0;;attempt++)
                    try { if (File.Exists(path)) File.Replace(temp,path,null); else File.Move(temp,path); break; }
                    catch (IOException) { if(attempt>=10)throw; Thread.Sleep(20); }
                    catch (UnauthorizedAccessException) { if(attempt>=10)throw; Thread.Sleep(20); }
            }
            finally { if(File.Exists(temp))File.Delete(temp); }
        }
        public static void Write(string path, object value) { Bytes(path, new UTF8Encoding(false).GetBytes(Json(value))); }
    }
    public sealed class MachineConfig
    {
        public readonly string FilePath, Root, Bridge, Application, NativeRoot, Machine, Potential, Current, Evidence, DesktopTask;
        public readonly bool ExecutionEnabled;
        public readonly Dictionary<string, object> Values;
        public MachineConfig(string path)
        {
            if (!Path.IsPathRooted(path)) throw new Fault("CONFIG_PATH_REQUIRED", "必须指定配置文件绝对路径");
            FilePath=Path.GetFullPath(path); Values=IO.Read(FilePath);
            if(IO.Str(Values,"schema")!="cv-machine-config/1") throw new Fault("CONFIG_INVALID","配置版本不兼容");
            Machine=IO.Str(Values,"machine_id"); if(!System.Text.RegularExpressions.Regex.IsMatch(Machine,"^[A-Za-z0-9_-]{1,80}$")) throw new Fault("CONFIG_INVALID","请配置唯一machine_id");
            Root=Resolve("data_root",false); Bridge=Resolve("bridge_root",false); Application=Resolve("application",true); NativeRoot=Resolve("native_root",true);
            if(Application!="" && NativeRoot!="" && !String.Equals(Path.GetDirectoryName(Application),NativeRoot,StringComparison.OrdinalIgnoreCase))throw new Fault("CONFIG_INVALID","接入版EXE必须放在原仪器运行目录，不能只改变工作目录");
            if(Root==Bridge || Root.StartsWith(Bridge+"\\",StringComparison.OrdinalIgnoreCase) || Bridge.StartsWith(Root+"\\",StringComparison.OrdinalIgnoreCase)) throw new Fault("CONFIG_INVALID","任务与桥接目录必须独立");
            Potential=IO.Str(Values,"potential_unit"); Current=IO.Str(Values,"current_unit"); Evidence=IO.Str(Values,"expected_source_evidence","v15_source_gui");
            ExecutionEnabled=IO.Flag(Values,"execution_enabled");
            DesktopTask=IO.Str(Values,"desktop_launch_task");
            if(DesktopTask!="" && !System.Text.RegularExpressions.Regex.IsMatch(DesktopTask,"^[A-Za-z0-9_-]{1,100}$"))throw new Fault("CONFIG_INVALID","桌面启动任务名只接受字母、数字、下划线及连字符");
        }
        string Resolve(string key,bool optional)
        { string raw=IO.Str(Values,key); if(String.IsNullOrWhiteSpace(raw)){if(optional)return "";throw new Fault("CONFIG_INVALID","缺少目录配置："+key);} return Path.GetFullPath(Path.Combine(Path.GetDirectoryName(FilePath),raw)); }
        public void Units()
        { if((Potential!="V" && Potential!="mV") || (Current!="A" && Current!="mA")) throw new Fault("UNITS_NOT_CONFIGURED","必须按原CSV实际单位填写potential_unit与current_unit"); }
    }
}
