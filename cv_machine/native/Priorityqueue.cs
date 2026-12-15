using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    internal enum 任务队列状态
    {
        空闲,
        运行中,
        暂停中
    }

    /// <summary>
    /// 全局设备任务队列。
    ///
    /// 暂停是“协作式”的：正在执行的设备动作不会被强行中断，动作返回后，
    /// 队列会停在下一项任务之前。检查点可调用“暂停并等待恢复Async”，在同一
    /// 任务内部等待人工处理，并在恢复后重新执行检查，避免跳过安全条件。
    /// </summary>
    internal static class Priorityqueue
    {
        private static readonly object 同步锁 = new object();
        private static readonly LinkedList<(int priority, Func<Task> task)> taskQueue =
            new LinkedList<(int, Func<Task>)>();

        private static bool isProcessing;
        public static bool AgentIsBusy { get { lock (同步锁) { return isProcessing; } } }

        private static bool pauseRequested;
        private static bool agentRetrySafe;
        public static bool AgentRetrySafe {get {lock(同步锁)return pauseRequested && agentRetrySafe;}}
        private static string pauseReason = string.Empty;
        private static TaskCompletionSource<bool> 恢复信号;

        public static event Action<任务队列状态, string> 状态变化;
        public static event Action<Exception> 任务异常;

        public static bool 已暂停
        {
            get
            {
                lock (同步锁)
                {
                    return pauseRequested;
                }
            }
        }

        public static string 暂停原因
        {
            get
            {
                lock (同步锁)
                {
                    return pauseReason;
                }
            }
        }

        public static int 待执行任务数
        {
            get
            {
                lock (同步锁)
                {
                    return taskQueue.Count;
                }
            }
        }

        /// <summary>
        /// 添加任务。数字越小优先级越高；相同优先级保持先进先出。
        /// </summary>
        public static void 添加_Task(Func<Task> task, int priority = 0)
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            if (task == null)
            {
                throw new ArgumentNullException(nameof(task));
            }

            if (AgentWorkflowBridge.Abandoned) throw new InvalidOperationException("Agent流程已停止");
            long executionGeneration=CVRemote.OperatorControl.ExecutionGeneration;
            Func<Task> original=task;
            task=async()=>{using(CVRemote.OperatorControl.EnterExecution(executionGeneration)){CVRemote.OperatorControl.ThrowIfStopped();await original();}};
            bool 需要启动执行器 = false;
            bool 当前暂停;
            string 当前暂停原因;

            lock (同步锁)
            {
                var node = taskQueue.First;
                while (node != null && node.Value.priority <= priority)
                {
                    node = node.Next;
                }

                if (node == null)
                {
                    taskQueue.AddLast((priority, task));
                }
                else
                {
                    taskQueue.AddBefore(node, (priority, task));
                }

                if (!isProcessing)
                {
                    isProcessing = true;
                    需要启动执行器 = true;
                }

                当前暂停 = pauseRequested;
                当前暂停原因 = pauseReason;
            }

            if (需要启动执行器)
            {
                通知状态(当前暂停 ? 任务队列状态.暂停中 : 任务队列状态.运行中, 当前暂停原因);
                _ = 异步_Task_执行();
            }
        }

        /// <summary>
        /// 加入一个可恢复检查点。检查不通过时暂停；人工点击恢复后自动重新检查，
        /// 只有检查返回 true 才会执行后续任务。
        /// </summary>
        public static void 添加可恢复检查点(
            string 检查点名称,
            Func<Task<bool>> 检查函数,
            string 失败提示,
            int priority = 0)
        {
            添加_Task(
                () => 执行可恢复检查点Async(检查点名称, 检查函数, 失败提示),
                priority);
        }

        // 261126-codex修改：视觉首次失败时通知并暂停；人工复检仍失败时，要求再次人工确认现场安全后强制放行。
        public static void 添加视觉人工复检检查点(
            string 检查点名称,
            Func<Task<bool>> 检查函数,
            string 失败提示,
            Func<string, Task> 首次失败通知,
            int priority = 0)
        {
            添加_Task(async () =>
            {
                bool 首次通过 = await 安全执行检查Async(检查点名称, 检查函数, "首次检查");
                if (首次通过) return;

                系统运行日志.警告("视觉", "自动识别暂停", $"检查点={检查点名称}；原因={失败提示}");
                if (首次失败通知 != null)
                {
                    try { await 首次失败通知(失败提示); }
                    catch (Exception ex) { 系统运行日志.异常("视觉", "暂停通知异常", ex); }
                }

                await 暂停并等待恢复Async(失败提示 + "；点击“确认并复检”后将执行第二次识别");

                bool 二次通过 = await 安全执行检查Async(检查点名称, 检查函数, "人工复检");
                if (二次通过)
                {
                    系统运行日志.信息("视觉", "人工复检通过", $"检查点={检查点名称}");
                    return;
                }

                string 人工放行提示 = $"检查点“{检查点名称}”第二次识别仍失败。请人工确认现场安全；再次点击“确认并复检”将强制继续流程。";
                系统运行日志.警告("视觉", "等待人工安全放行", 人工放行提示);
                await 暂停并等待恢复Async(人工放行提示);
                系统运行日志.警告("视觉", "人工强制放行", $"检查点={检查点名称}；第二次识别失败后由人工确认继续");
            }, priority);
        }

        // 261126-codex修改：统一捕获视觉检查异常并写入批次日志。
        private static async Task<bool> 安全执行检查Async(string 检查点名称, Func<Task<bool>> 检查函数, string 阶段)
        {
            try
            {
                bool 结果 = await 检查函数();
                系统运行日志.信息("视觉", 阶段, $"检查点={检查点名称}；结果={(结果 ? "通过" : "失败")}");
                return 结果;
            }
            catch (Exception ex)
            {
                系统运行日志.异常("视觉", $"{阶段}异常；检查点={检查点名称}", ex);
                return false;
            }
        }

        public static async Task 执行可恢复检查点Async(
            string 检查点名称,
            Func<Task<bool>> 检查函数,
            string 失败提示)
        {
            if (检查函数 == null)
            {
                throw new ArgumentNullException(nameof(检查函数));
            }

            while (true)
            {
                if (AgentWorkflowBridge.Abandoned) throw new OperationCanceledException("任务已停止");
                bool 检查通过 = false;
                Exception 检查异常 = null;

                try
                {
                    检查通过 = await 检查函数();
                }
                catch (Exception ex)
                {
                    检查异常 = ex;
                }

                if (检查通过)
                {
                    return;
                }

                string 原因 = string.IsNullOrWhiteSpace(失败提示)
                    ? $"检查点“{检查点名称}”未通过"
                    : 失败提示;

                if (检查异常 != null)
                {
                    原因 += $"；检查异常：{检查异常.Message}";
                    暂停(原因);
                    安全触发任务异常(检查异常);
                    await 等待恢复Async();
                }
                else
                {
                    await 暂停并等待恢复Async(原因);
                }
                // 恢复后回到循环开头，再次执行检查函数，不能人工绕过复检。
            }
        }

        /// <summary>
        /// 请求暂停。当前动作安全返回后，队列不会取出下一项任务。
        /// </summary>
        public static void 暂停(string 原因)
        {暂停核心(原因,false);}
        private static void 暂停核心(string 原因,bool 可自动重试)
        {
            string 有效原因 = string.IsNullOrWhiteSpace(原因) ? "等待人工确认" : 原因.Trim();
            bool 本次新进入暂停 = false;

            lock (同步锁)
            {
                if (!pauseRequested)
                {
                    pauseRequested = true;
                    本次新进入暂停 = true;
                    恢复信号 = new TaskCompletionSource<bool>(
                        TaskCreationOptions.RunContinuationsAsynchronously);
                }

                pauseReason = 有效原因;
                agentRetrySafe=可自动重试;
            }

            通知状态(任务队列状态.暂停中, 有效原因);
            // 261126-codex修改：记录所有流程暂停原因。
            系统运行日志.警告("任务队列", "暂停", 有效原因);
            // 261126-codex修改：任何程序识别出的异常只在首次进入暂停时发送一次邮件；人工手动暂停不报警。
            if (本次新进入暂停 && !string.Equals(有效原因, "操作人员手动暂停", StringComparison.Ordinal))
            {
                _ = 邮件通知服务.发送异常暂停通知Async("任务队列", 有效原因);
            }
        }

        /// <summary>
        /// 在当前任务内部暂停并等待人工恢复。
        /// </summary>
        public static async Task 暂停并等待恢复Async(string 原因,bool 可自动重试=false)
        {
            暂停核心(原因,可自动重试);
            await 等待恢复Async();
            if (AgentWorkflowBridge.Abandoned) throw new OperationCanceledException("任务已停止");
        }

        /// <summary>
        /// 人工确认后恢复。返回 false 表示调用时并未暂停。
        /// </summary>
        public static bool 恢复(bool requireAgentSafe=false)
        {
            TaskCompletionSource<bool> 待释放信号;
            bool 需要启动执行器 = false;
            bool 仍有任务;
            bool 当前正在执行;

            lock (同步锁)
            {
                if (requireAgentSafe && !agentRetrySafe)return false;
                if (!pauseRequested)
                {
                    return false;
                }

                pauseRequested = false;
                agentRetrySafe=false;
                pauseReason = string.Empty;
                待释放信号 = 恢复信号;
                恢复信号 = null;
                仍有任务 = taskQueue.Count > 0;

                if (!isProcessing && 仍有任务)
                {
                    isProcessing = true;
                    需要启动执行器 = true;
                }

                当前正在执行 = isProcessing;
            }

            待释放信号?.TrySetResult(true);
            // 261126-codex修改：记录人工恢复操作。
            系统运行日志.信息("任务队列", "恢复", "操作人员确认恢复流程");
            通知状态((当前正在执行 || 仍有任务) ? 任务队列状态.运行中 : 任务队列状态.空闲, string.Empty);

            if (需要启动执行器)
            {
                _ = 异步_Task_执行();
            }

            return true;
        }

        private static Task 等待恢复Async()
        {
            lock (同步锁)
            {
                if (!pauseRequested || 恢复信号 == null)
                {
                    return Task.CompletedTask;
                }

                return 恢复信号.Task;
            }
        }

        private static async Task 异步_Task_执行()
        {
            while (true)
            {
                if (AgentWorkflowBridge.Abandoned)
                {
                    lock (同步锁) { taskQueue.Clear(); isProcessing = false; }
                    return;
                }
                await 等待恢复Async();
                if (AgentWorkflowBridge.Abandoned) { lock (同步锁) { taskQueue.Clear(); isProcessing = false; } return; }

                Func<Task> 当前任务;
                lock (同步锁)
                {
                    // 等待返回到加锁之间仍可能收到暂停请求，不能越过暂停点。
                    if (pauseRequested)
                    {
                        continue;
                    }

                    if (taskQueue.Count == 0)
                    {
                        isProcessing = false;
                        当前任务 = null;
                    }
                    else
                    {
                        当前任务 = taskQueue.First.Value.task;
                        taskQueue.RemoveFirst();
                    }
                }

                if (当前任务 == null)
                {
                    bool 确实空闲;
                    lock (同步锁)
                    {
                        确实空闲 = !isProcessing && taskQueue.Count == 0;
                    }

                    if (确实空闲)
                    {
                        通知状态(任务队列状态.空闲, string.Empty);
                    }
                    return;
                }

                try
                {
                    通知状态(任务队列状态.运行中, string.Empty);
                    AgentWorkflowBridge.ActionStarted();
                    await 当前任务();
                }
                catch (Exception ex)
                {
                    暂停($"自动任务发生未处理异常：{ex.Message}");
                    安全触发任务异常(ex);
                }
            }
        }

        /// <summary>
        /// 仅用于明确放弃当前批次。一般故障请使用“暂停”，否则会丢失后续流程。
        /// </summary>
        public static void 清空队列()
        {
            lock (同步锁)
            {
                taskQueue.Clear();
            }

            Console.WriteLine("任务队列已清空！");
        }

        internal static void 重新发布状态()
        {
            任务队列状态 状态;
            string 原因;
            lock (同步锁)
            {
                状态 = pauseRequested ? 任务队列状态.暂停中 :
                    (isProcessing || taskQueue.Count != 0 ? 任务队列状态.运行中 : 任务队列状态.空闲);
                原因 = pauseReason;
            }
            通知状态(状态, 原因);
        }

        private static void 通知状态(任务队列状态 状态, string 原因)
        {
            try
            {
                状态变化?.Invoke(状态, 原因 ?? string.Empty);
            }
            catch (Exception ex)
            {
                Console.WriteLine("队列状态通知失败：" + ex.Message);
            }
        }

        private static void 安全触发任务异常(Exception ex)
        {
            try
            {
                任务异常?.Invoke(ex);
            }
            catch (Exception eventException)
            {
                Console.WriteLine("任务异常通知失败：" + eventException.Message);
            }
        }
    }
}
