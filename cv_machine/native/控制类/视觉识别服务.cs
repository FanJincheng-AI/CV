using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace 自动化CV测试平台.控制类
{
    internal sealed class 视觉识别结果
    {
        public bool 成功 { get; set; }
        public string 类别 { get; set; }
        public double 置信度 { get; set; }
        public string 错误信息 { get; set; }
        public string 图片路径 { get; set; }
    }

    internal static class 视觉识别服务
    {
        public static async Task<视觉识别结果> 识别Async(string 图片路径)
        {
            var 结果 = new 视觉识别结果 { 成功 = false, 图片路径 = 图片路径 };
            try
            {
                string Python路径 = Setting.ReadItem("Python路径");
                if (string.IsNullOrWhiteSpace(Python路径))
                {
                    Python路径 = @"D:\ProgramFiles\Anaconda\envs\Python_3_10\python.exe";
                }

                string 脚本路径 = 解析路径(Setting.ReadItem("视觉识别脚本"), "vision_inference.py");
                string 模型路径 = 解析路径(Setting.ReadItem("视觉模型路径"), "vision_model.onnx");
                string 标签路径 = 解析路径(Setting.ReadItem("视觉标签路径"), "vision_labels.txt");
                int 推理超时毫秒 = 30000;
                int.TryParse(Setting.ReadItem("视觉推理超时ms"), out 推理超时毫秒);
                if (推理超时毫秒 <= 0) 推理超时毫秒 = 30000;

                if (!File.Exists(图片路径))
                {
                    结果.错误信息 = "待识别图片不存在：" + 图片路径;
                    return 结果;
                }
                if (!File.Exists(脚本路径))
                {
                    结果.错误信息 = "视觉识别脚本不存在：" + 脚本路径;
                    return 结果;
                }
                if (!File.Exists(模型路径))
                {
                    结果.错误信息 = "视觉模型不存在：" + 模型路径;
                    return 结果;
                }

                var 启动信息 = new ProcessStartInfo
                {
                    FileName = Python路径,
                    Arguments =
                        $"\"{脚本路径}\" --image \"{图片路径}\" --model \"{模型路径}\" --labels \"{标签路径}\"",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8
                };

                using (var 进程 = new Process { StartInfo = 启动信息 })
                {
                    if (!进程.Start())
                    {
                        结果.错误信息 = "无法启动视觉识别进程";
                        return 结果;
                    }

                    Task<string> 标准输出任务 = 进程.StandardOutput.ReadToEndAsync();
                    Task<string> 错误输出任务 = 进程.StandardError.ReadToEndAsync();
                    bool 正常退出 = await Task.Run(() => 进程.WaitForExit(推理超时毫秒));
                    if (!正常退出)
                    {
                        try { 进程.Kill(); } catch { }
                        结果.错误信息 = $"视觉识别超时（{推理超时毫秒} ms）";
                        return 结果;
                    }

                    string 标准输出 = (await 标准输出任务).Trim();
                    string 错误输出 = (await 错误输出任务).Trim();
                    if (进程.ExitCode != 0)
                    {
                        结果.错误信息 = string.IsNullOrWhiteSpace(错误输出)
                            ? "视觉识别程序异常退出，退出码：" + 进程.ExitCode
                            : 错误输出;
                        return 结果;
                    }

                    var serializer = new JavaScriptSerializer();
                    var 数据 = serializer.Deserialize<Dictionary<string, object>>(标准输出);
                    if (数据 == null || !数据.ContainsKey("label") || !数据.ContainsKey("confidence"))
                    {
                        结果.错误信息 = "视觉识别输出格式不正确：" + 标准输出;
                        return 结果;
                    }

                    结果.类别 = 数据["label"]?.ToString()?.Trim().ToUpperInvariant();
                    if (!double.TryParse(
                        数据["confidence"]?.ToString(),
                        NumberStyles.Float,
                        CultureInfo.InvariantCulture,
                        out double 置信度))
                    {
                        结果.错误信息 = "无法解析视觉识别置信度";
                        return 结果;
                    }

                    结果.置信度 = 置信度;
                    结果.成功 = true;
                    return 结果;
                }
            }
            catch (Exception ex)
            {
                结果.错误信息 = "视觉识别调用异常：" + ex.Message;
                return 结果;
            }
        }

        private static string 解析路径(string 配置值, string 默认文件名)
        {
            string 路径 = string.IsNullOrWhiteSpace(配置值) ? 默认文件名 : 配置值.Trim();
            return Path.IsPathRooted(路径) ? 路径 : Path.Combine(AppDomain.CurrentDomain.BaseDirectory, 路径);
        }
    }
}
