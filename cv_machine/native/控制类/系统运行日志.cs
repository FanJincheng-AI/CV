using System;
using System.IO;
using System.Text;

namespace 自动化CV测试平台.控制类
{
    // 261126-codex修改：新增统一运行日志；同一实验批次写入同一个txt文件，不自动删除。
    internal static class 系统运行日志
    {
        private static readonly object 日志锁 = new object();
        private static string 当前批次号 = "未开始批次";

        public static void 开始批次(string 批次号)
        {
            当前批次号 = string.IsNullOrWhiteSpace(批次号)
                ? DateTime.Now.ToString("yyyyMMdd_HHmmss")
                : 批次号.Trim();
            记录("INFO", "系统", "批次开始", $"批次号={当前批次号}");
        }

        public static void 记录(string 级别, string 模块, string 动作, string 内容)
        {
            try
            {
                lock (日志锁)
                {
                    string 保存路径 = Setting.ReadItem("分析仪保存路径");
                    if (string.IsNullOrWhiteSpace(保存路径))
                    {
                        保存路径 = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "分析仪数据");
                    }
                    Directory.CreateDirectory(保存路径);

                    string 安全批次号 = 清理文件名(当前批次号);
                    string 日志路径 = Path.Combine(保存路径, $"系统运行日志_{安全批次号}.txt");
                    string 行 = $"[{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff}] | {级别} | {模块} | {动作} | {内容}{Environment.NewLine}";
                    File.AppendAllText(日志路径, 行, new UTF8Encoding(true));
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine("系统运行日志写入失败：" + ex.Message);
            }
        }

        public static void 信息(string 模块, string 动作, string 内容) => 记录("INFO", 模块, 动作, 内容);
        public static void 警告(string 模块, string 动作, string 内容) => 记录("WARN", 模块, 动作, 内容);
        public static void 异常(string 模块, string 动作, Exception ex) =>
            记录("ERROR", 模块, 动作, ex == null ? "未知异常" : ex.ToString());

        private static string 清理文件名(string value)
        {
            foreach (char invalid in Path.GetInvalidFileNameChars()) value = value.Replace(invalid, '_');
            return value;
        }
    }
}
