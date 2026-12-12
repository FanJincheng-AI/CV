using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using ECCore;

namespace 自动化CV测试平台.控制类
{
    internal sealed class 通道分析结果
    {
        public int 通道 { get; set; }
        public string 样品编号 { get; set; }
        public bool 成功 { get; set; }
        public int 尝试次数 { get; set; }
        public bool 发生过自动重试 { get; set; }
        public string 输出文件 { get; set; }
        public string 错误信息 { get; set; }
    }

    internal sealed class 通道分析上下文
    {
        public int 通道 { get; set; }
        public string 样品编号 { get; set; }
        public 分析仪参数 参数 { get; set; }
        public string 文件后缀 { get; set; }
        public int 尝试次数 { get; set; }
    }

    /// <summary>
    /// 三通道并发 CV 控制。每个通道独立采集、保存和重试。
    /// </summary>
    internal static class 三通道分析服务
    {
        private static readonly object 日志锁 = new object();

        private static void ThrowIfCancelled()
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            if(AgentWorkflowBridge.RemoteMode && AgentWorkflowBridge.Abandoned)throw new OperationCanceledException("原流程已停止，禁止继续采集");
        }

        public static async Task<bool> 执行Async(
            string 文件后缀,
            string[] 样品编号,
            Dictionary<string, 分析仪参数> 参数表,
            Dictionary<string, List<Dictionary<string, double>>> 固体参数记录,
            string 批处理批次号,
            int 三通道批次序号)
        {
            ThrowIfCancelled();
            string 保存路径 = Setting.ReadItem("分析仪保存路径");
            if (string.IsNullOrWhiteSpace(保存路径))
            {
                保存路径 = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "分析仪数据");
            }
            保存路径 = AgentWorkflowBridge.AnalysisOutputDirectory(保存路径);
            Directory.CreateDirectory(保存路径);

            // ==================================================
            // 不再每组三通道生成批次号
            // 而是使用整个批处理传进来的批次号
            // ==================================================

            if (string.IsNullOrWhiteSpace(批处理批次号))
            {
                // 兜底，防止有人单独调用三通道分析服务
                批处理批次号 =
                    DateTime.Now.ToString("yyyyMMdd_HHmmss");
            }

            // ==================================================
            // 三通道批次序号保险
            // ==================================================

            if (三通道批次序号 <= 0)
            {
                三通道批次序号 = 1;
            }

            // 整个大批处理共用同一个日志文件

            string 日志路径 = Path.Combine(
                保存路径,
                $"实验运行日志_{批处理批次号}.txt");

            string 实验类型名称 =
                string.IsNullOrWhiteSpace(文件后缀)
                ? "样品"
                : 文件后缀;

            string 当前三通道样品 =
                样品编号 == null
                ? ""
                : string.Join(
                    "、",
                    样品编号.Where(
                        x => !string.IsNullOrWhiteSpace(x)));

            写日志(
                日志路径,
                "");

            写日志(
                日志路径,
                "============================================================");

            写日志(
                日志路径,
                $"第{三通道批次序号}批三通道测试开始");

            写日志(
                日志路径,
                $"测试类型：{实验类型名称}");

            写日志(
                日志路径,
                $"本批样品：{当前三通道样品}");

            写日志(
                日志路径,
                "运行规则：CH1立即启动、CH2延迟1秒、CH3延迟2秒；空通道跳过；失败通道自动重试1次；人工恢复后仅测试失败通道");

            var 上下文列表 = new List<通道分析上下文>();
            bool 存在参数配置错误 = false;
            for (int i = 0; i < 3; i++)
            {
                string 编号 = 样品编号 != null && i < 样品编号.Length ? 样品编号[i] : null;
                if (string.IsNullOrWhiteSpace(编号))
                {
                    写日志(日志路径, $"CH{i + 1}：本批未使用，跳过测试");
                    continue;
                }
                if (!参数表.TryGetValue(编号, out 分析仪参数 参数))
                {
                    写日志(日志路径, $"CH{i + 1}：未找到样品 {编号} 的CV参数");
                    存在参数配置错误 = true;
                    continue;
                }

                上下文列表.Add(new 通道分析上下文
                {
                    通道 = i + 1,
                    样品编号 = 编号,
                    参数 = 参数,
                    文件后缀 = 文件后缀
                });
            }

            if (存在参数配置错误)
            {
                写日志(日志路径, "批次状态：有效样品缺少CV参数，未启动任何通道");
                return false;
            }

            if (上下文列表.Count == 0)
            {
                写日志(日志路径, "批次状态：没有可测试的样品，未启动任何通道");
                return false;
            }

            通道分析结果[] 当前结果 = await Task.WhenAll(
                上下文列表
                    .OrderBy(x => x.通道)
                    .Select(x => 执行含一次自动重试Async(
                        x,
                        保存路径,
                        日志路径,
                        固体参数记录,
                        (x.通道 - 1) * 1000)));

            while (当前结果.Any(x => !x.成功))
            {
                string 失败通道 = string.Join("、", 当前结果.Where(x => !x.成功).Select(x => "CH" + x.通道));
                bool 可自动重试=当前结果.Where(x=>!x.成功).All(x=>
                    !分析仪控制类.是否正在实验(x.通道) &&
                    ((x.错误信息??"").Contains("秒内未接收到数据") || x.错误信息=="实验已结束但未获得有效数据" || x.错误信息=="未获得有效数据"));
                写日志(日志路径, $"自动重试后仍失败：{失败通道}；"+(可自动重试?"可在任务授权内重试原失败通道":"需要现场处理"));
                await Priorityqueue.暂停并等待恢复Async(
                    $"{失败通道} 自动重试后仍失败，仅重新测试失败通道，不重新执行配液/机械臂。",可自动重试);

                var 失败上下文 = 上下文列表
                    .Where(c => 当前结果.Any(r => !r.成功 && r.通道 == c.通道))
                    .ToList();

                通道分析结果[] 人工恢复结果 = await Task.WhenAll(
                    失败上下文.Select(x => 执行单次Async(x, 保存路径, 日志路径, 固体参数记录, false)));

                var 更新结果 = 当前结果.ToDictionary(x => x.通道);
                foreach (通道分析结果 结果 in 人工恢复结果)
                {
                    if (更新结果.TryGetValue(结果.通道, out 通道分析结果 历史结果))
                    {
                        结果.发生过自动重试 =
                            结果.发生过自动重试 || 历史结果.发生过自动重试;
                    }
                    更新结果[结果.通道] = 结果;
                }
                当前结果 = 更新结果.OrderBy(x => x.Key).Select(x => x.Value).ToArray();
            }

            写日志(日志路径, "");
            foreach (通道分析结果 结果 in 当前结果.OrderBy(x => x.通道))
            {
                await AgentWorkflowBridge.ExportCurveAsync(结果.样品编号, 结果.通道, 三通道批次序号, 文件后缀, 结果.输出文件, 结果.尝试次数, 结果.发生过自动重试, 日志路径, 参数表[结果.样品编号]);
                写日志(
                    日志路径,
                    $"CH{结果.通道} | 样品={结果.样品编号} | 文件={结果.输出文件} | " +
                    $"尝试次数={结果.尝试次数} | 自动重试={(结果.发生过自动重试 ? "是" : "否")} | 最终结果=成功");
            }
            // ======================================================
            // 当前三通道阶段结束
            // ======================================================

            写日志(
                日志路径,
                $"第{三通道批次序号}批三通道测试完成 | " +
                $"类型={实验类型名称} | " +
                $"时间={DateTime.Now:yyyy-MM-dd HH:mm:ss}");

            写日志(
                日志路径,
                "============================================================");

            return true;
        }

        private static async Task<通道分析结果> 执行含一次自动重试Async(
            通道分析上下文 上下文,
            string 保存路径,
            string 日志路径,
            Dictionary<string, List<Dictionary<string, double>>> 固体参数记录,
            int 首次启动延时毫秒)
        {
            通道分析结果 首次结果 = await 执行单次Async(
                上下文,
                保存路径,
                日志路径,
                固体参数记录,
                false,
                首次启动延时毫秒);
            if (首次结果.成功)
            {
                return 首次结果;
            }

            写日志(日志路径, $"CH{上下文.通道} 首次失败，准备自动重试1次：{首次结果.错误信息}");
            await Task.Delay(2000);
            通道分析结果 重试结果 = await 执行单次Async(
                上下文,
                保存路径,
                日志路径,
                固体参数记录,
                true,
                0);
            重试结果.发生过自动重试 = true;
            return 重试结果;
        }

        private static async Task<通道分析结果> 执行单次Async(
            通道分析上下文 上下文,
            string 保存路径,
            string 日志路径,
            Dictionary<string, List<Dictionary<string, double>>> 固体参数记录,
            bool 是自动重试,
            int 启动延时毫秒 = 0)
        {
            上下文.尝试次数++;
            var 结果 = new 通道分析结果
            {
                通道 = 上下文.通道,
                样品编号 = 上下文.样品编号,
                尝试次数 = 上下文.尝试次数,
                发生过自动重试 = 是自动重试
            };

            string 后缀 = 上下文.文件后缀 ?? "样品";
            string 文件名 = $"{上下文.样品编号}{后缀}.csv";
            string 完整路径 = Path.Combine(保存路径, 文件名);
            结果.输出文件 = Path.GetFullPath(完整路径);
            写日志(日志路径, $"CH{上下文.通道} 第{上下文.尝试次数}次测试开始，样品={上下文.样品编号}");

            try
            {
                if (启动延时毫秒 > 0)
                {
                    写日志(
                        日志路径,
                        $"CH{上下文.通道} 等待{启动延时毫秒 / 1000.0:F1}秒后启动");
                    await Task.Delay(启动延时毫秒);
                }

                if (分析仪控制类.是否正在实验(上下文.通道))
                {
                    bool 已停止 = await 分析仪控制类.停止并等待Async(上下文.通道);
                    if (!已停止)
                    {
                        结果.错误信息 = "上一次实验仍未停止，禁止启动新实验";
                        写日志(日志路径, $"CH{上下文.通道} 第{上下文.尝试次数}次测试失败：{结果.错误信息}");
                        return 结果;
                    }
                }

                ThrowIfCancelled();
                string 启动错误 = await Task.Run(() => {
                    ThrowIfCancelled();
                    return 分析仪控制类.启动多圈循环伏安(上下文.通道, 上下文.参数);
                });
                if (!string.IsNullOrWhiteSpace(启动错误))
                {
                    结果.错误信息 = "启动实验失败：" + 启动错误;
                    写日志(
                        日志路径,
                        $"CH{上下文.通道} 第{上下文.尝试次数}次测试失败：{结果.错误信息}");
                    return 结果;
                }

                写日志(
                    日志路径,
                    $"CH{上下文.通道} 第{上下文.尝试次数}次启动命令已发送");
                await Task.Delay(3000);

                bool 已收到数据 = false;
                double 连续空数据毫秒 = 0;
                DateTime 开始时间 = DateTime.Now;
                int 首帧超时秒 = 30;
                int.TryParse(Setting.ReadItem("分析仪首帧超时秒"), out 首帧超时秒);
                if (首帧超时秒 <= 0) 首帧超时秒 = 30;
                var 数据行 = new List<string>();

                while (true)
                {
                    if (!已收到数据 && (DateTime.Now - 开始时间).TotalSeconds >= 首帧超时秒)
                    {
                        结果.错误信息 = $"{首帧超时秒}秒内未接收到数据";
                        await 分析仪控制类.停止并等待Async(上下文.通道);
                        break;
                    }

                    (float[] Time, float[] E, float[] I) =
                        await 分析仪控制类.ShowExperimentDataAsync(上下文.通道);
                    ThrowIfCancelled();
                    bool 正在实验 = 分析仪控制类.是否正在实验(上下文.通道);
                    bool 全空 = (Time == null || Time.Length == 0) &&
                                (E == null || E.Length == 0) &&
                                (I == null || I.Length == 0);
                    if (全空)
                    {
                        if (!正在实验)
                        {
                            if (!已收到数据) 结果.错误信息 = "实验已结束但未获得有效数据";
                            break;
                        }

                        if (已收到数据)
                        {
                            连续空数据毫秒 += 300;
                            if (连续空数据毫秒 >= 30000)
                            {
                                结果.错误信息 = "实验状态长时间未结束且无新数据";
                                await 分析仪控制类.停止并等待Async(上下文.通道);
                                break;
                            }
                        }
                        await Task.Delay(300);
                        continue;
                    }

                    if (Time == null || E == null || I == null ||
                        Time.Length != E.Length || E.Length != I.Length)
                    {
                        结果.错误信息 = "分析仪返回的Time/E/I数组长度不一致";
                        await 分析仪控制类.停止并等待Async(上下文.通道);
                        break;
                    }

                    已收到数据 = true;
                    连续空数据毫秒 = 0;
                    for (int i = 0; i < E.Length; i++)
                    {
                        数据行.Add(string.Join(",",
                            Time[i].ToString(CultureInfo.InvariantCulture),
                            E[i].ToString(CultureInfo.InvariantCulture),
                            I[i].ToString(CultureInfo.InvariantCulture)));
                    }
                    if (!正在实验) break;
                    await Task.Delay(300);
                }

                if (!string.IsNullOrWhiteSpace(结果.错误信息) || 数据行.Count == 0)
                {
                    if (string.IsNullOrWhiteSpace(结果.错误信息)) 结果.错误信息 = "未获得有效数据";
                    写日志(日志路径, $"CH{上下文.通道} 第{上下文.尝试次数}次测试失败：{结果.错误信息}");
                    return 结果;
                }

                ThrowIfCancelled();
                using (var writer = new StreamWriter(完整路径, false, new UTF8Encoding(true)))
                {
                    writer.WriteLine("Time,E,I");
                    foreach (string 行 in 数据行) writer.WriteLine(行);
                }

                保存固体参数(保存路径, 上下文.样品编号, 固体参数记录);
                结果.成功 = true;
                结果.错误信息 = string.Empty;
                写日志(日志路径, $"CH{上下文.通道} 第{上下文.尝试次数}次测试成功，保存={文件名}");
                return 结果;
            }
            catch (OperationCanceledException) { throw; }
            catch (Exception ex)
            {
                结果.错误信息 = ex.Message;
                写日志(日志路径, $"CH{上下文.通道} 第{上下文.尝试次数}次测试异常：{ex.Message}");
                return 结果;
            }
        }

        private static void 保存固体参数(
            string 保存路径,
            string 样品编号,
            Dictionary<string, List<Dictionary<string, double>>> 固体参数记录)
        {
            if (!固体参数记录.TryGetValue(样品编号, out var 参数列表) ||
                参数列表 == null || 参数列表.Count == 0)
            {
                return;
            }

            string 路径 = Path.Combine(保存路径, $"{样品编号}固体加粉参数.csv");
            using (var writer = new StreamWriter(路径, false, new UTF8Encoding(true)))
            {
                writer.WriteLine("序号," + string.Join(",", 参数列表[0].Keys));
                int 序号 = 1;
                foreach (var 记录 in 参数列表)
                {
                    writer.WriteLine(
                        序号++ + "," +
                        string.Join(",", 记录.Values.Select(v => v.ToString("F3", CultureInfo.InvariantCulture))));
                }
            }
        }

        private static void 写日志(string 日志路径, string 内容)
        {
            lock (日志锁)
            {
                File.AppendAllText(
                    日志路径,
                    $"[{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff}] {内容}{Environment.NewLine}",
                    new UTF8Encoding(true));
            }
        }
    }
}
