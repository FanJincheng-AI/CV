using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    internal class 机械臂控制类
    {
        public static TcpClient tcpClient;
        public static NetworkStream tcp_流;
        // 261126-codex修改：机械臂掉电/重连后串口模式会丢失，夹爪动作前必须重新初始化并实读验证。
        private static readonly SemaphoreSlim 夹爪配置锁 = new SemaphoreSlim(1, 1);
        private static bool 夹爪通信已配置;
        // 261126-codex修改：滑台安全联锁。机械臂一旦开始运动立即撤销许可，只有完整轨迹和末点验证通过才恢复。
        private static readonly object 安全状态锁 = new object();
        private static bool 允许滑台移动;
        private static int[] 最近验证末点;
        private static string 最近安全状态 = "程序启动后尚未验证机械臂安全点";


        public static async Task<bool> 确保连接正常()
        {
            if (tcpClient != null && tcpClient.Client != null && tcpClient.Client.Connected)
            {
                bool isSocketClosed = tcpClient.Client.Poll(1, SelectMode.SelectRead) && tcpClient.Client.Available == 0;
                if (!isSocketClosed && tcp_流 != null)
                    return true;
            }

            Console.WriteLine("连接失效，尝试重连...");
            return await 机械臂连接_TCP();
        }

        public static async Task<bool> 机械臂连接_TCP()
        {
            try
            {
                夹爪通信已配置 = false; // 261126-codex修改：任何新TCP连接都必须重新配置机械臂串口。
                string ip = Setting.ReadItem("机械臂IP");
                string port = Setting.ReadItem("机械臂端口");

                if (!int.TryParse(port, out int intPort))
                {
                    MessageBox.Show("端口错误");
                    return false;
                }

                tcpClient = new TcpClient();

                // 创建连接任务
                var connectTask = tcpClient.ConnectAsync(ip, intPort);

                // 创建超时任务（3 秒）
                var timeoutTask = Task.Delay(3000);

                // 等待哪个先完成
                var completedTask = await Task.WhenAny(connectTask, timeoutTask);

                if (completedTask == timeoutTask)
                {
                    tcpClient.Close(); // 如果超时，关闭连接
                    Console.WriteLine("连接超时！");
                    return false;
                }

                // 成功连接后继续
                tcp_流 = tcpClient.GetStream();
                Console.WriteLine($"已成功建立连接到设备：{ip}:{port}");
                return true;
            }
            catch (Exception ex)
            {
                Console.WriteLine("连接失败: " + ex.Message);
                return false;
            }
        }

        public static async Task<int[]> 机械臂点位查询()
        {
            if (!await 确保连接正常())
            {
                MessageBox.Show("机械臂未连接，尝试重连失败！");
                return null;
            }

            try
            {
                var json = "{\"command\": \"get_current_arm_state\"}\r\n";
                byte[] data = Encoding.UTF8.GetBytes(json);
                await tcp_流.WriteAsync(data, 0, data.Length);

                var buffer = new byte[4096];
                var 收到的字符串 = new StringBuilder();

                var timeout = TimeSpan.FromSeconds(3);
                var startTime = DateTime.Now;

                while (DateTime.Now - startTime < timeout)
                {
                    if (tcp_流.DataAvailable)
                    {
                        int bytesRead = await tcp_流.ReadAsync(buffer, 0, buffer.Length);
                        if (bytesRead > 0)
                        {
                            收到的字符串.Append(Encoding.UTF8.GetString(buffer, 0, bytesRead));

                            // 按行分隔（多个 JSON 用 \r\n）
                            string[] 数据 = 收到的字符串.ToString().Replace("\r\n", "\r").Split('\r');

                            foreach (var item in 数据)
                            {
                                if (item.Contains("current_arm_state"))
                                {
                                    点位数据 点位 = ParseToolData(item);
                                    var 中角度 = 点位.arm_state.joint;

                                    if (中角度 != null && 中角度.Count == 6)
                                    {
                                        return 中角度.ToArray();
                                    }
                                }
                            }
                        }
                    }

                    await Task.Delay(50);
                }
                Console.WriteLine("等待数据超时");
            }
            catch (Exception ex)
            {
                Console.WriteLine("异常: " + ex.Message);
            }

            return null;
        }

        public static async Task<bool> 机械臂运行(List<Dictionary<string, int>> 点位列表)
        {
            // 261126-codex修改：空路径不能被视为成功，且运动开始前撤销滑台许可。
            if (点位列表 == null || 点位列表.Count == 0)
            {
                设置滑台许可(false, null, "机械臂路径为空");
                系统运行日志.警告("机械臂", "路径拒绝", "点位列表为空");
                return false;
            }
            设置滑台许可(false, null, "机械臂路径正在执行");
            系统运行日志.信息("机械臂", "路径开始", $"点位数={点位列表.Count}");

            if (!await 确保连接正常())
            {
                MessageBox.Show("机械臂未连接，尝试重连失败！");
                return false;
            }

            for (int i = 0; i < 点位列表.Count; i++)
            {
                var 点位 = 点位列表[i];
                int trajectory_connect = (i == 点位列表.Count - 1) ? 0 : 1;

                string json =
                    $"{{\"command\":\"movej\",\"joint\":[" +
                    $"{点位["关节1"]},{点位["关节2"]},{点位["关节3"]}," +
                    $"{点位["关节4"]},{点位["关节5"]},{点位["关节6"]}]," +
                    $"\"v\":40,\"r\":0,\"trajectory_connect\":{trajectory_connect}}}\r\n";
                byte[] buffer = Encoding.UTF8.GetBytes(json);

                bool success = await 尝试发送并重连(json, buffer);
                if (!success)
                {
                    MessageBox.Show("发送失败并重试仍失败，终止运行");
                    return false;
                }
                // 261126-codex修改：仅记录每条路径指令的发送结果，不记录高频轮询。
                系统运行日志.信息("机械臂", "路径指令发送", $"序号={i + 1}/{点位列表.Count}；trajectory_connect={trajectory_connect}；joint=[{点位["关节1"]},{点位["关节2"]},{点位["关节3"]},{点位["关节4"]},{点位["关节5"]},{点位["关节6"]}]");
            }

            // 清空缓冲区
            try
            {
                while (tcp_流.DataAvailable)
                {
                    var buffer = new byte[1024];
                    tcp_流.Read(buffer, 0, buffer.Length);
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine("清空缓冲区异常: " + ex.Message);
            }

            bool 轨迹完成 = await 等待轨迹完成();
            if (!轨迹完成)
            {
                设置滑台许可(false, null, "机械臂轨迹状态未确认成功");
                return false;
            }

            // 261126-codex修改：第三层确认，查询六轴实际位置并与完整路径最后一个点比较。
            var 目标 = 点位列表[点位列表.Count - 1];
            int[] 目标末点 = { 目标["关节1"], 目标["关节2"], 目标["关节3"], 目标["关节4"], 目标["关节5"], 目标["关节6"] };
            bool 到位 = await 验证实际末点Async(目标末点);
            设置滑台许可(到位, 到位 ? 目标末点 : null, 到位 ? "机械臂完整路径和末点验证通过" : "机械臂实际末点验证失败");
            return 到位;
        }

        private static async Task<bool> 尝试发送并重连(string log指令内容, byte[] buffer)
        {
            int attempt = 0;

            // 261126-codex修改：发送重试限制为3次，避免断线时无限阻塞流程。
            while (attempt < 3)
            {
                try
                {
                    await tcp_流.WriteAsync(buffer, 0, buffer.Length);
                    Console.WriteLine($"发送成功（第 {attempt + 1} 次尝试）: {log指令内容}");
                    return true;
                }
                catch (Exception ex)
                {
                    attempt++;
                    Console.WriteLine($"发送失败（第 {attempt} 次尝试）：{ex.Message}");
                    Console.WriteLine("尝试重新连接...");

                    bool reconnected = await 机械臂连接_TCP();
                    if (!reconnected)
                    {
                        Console.WriteLine("重连失败，等待 1 秒后继续重试...");
                        await Task.Delay(1000);
                        continue;
                    }

                    // 261126-codex修改：夹爪指令发送期间若发生重连，必须先恢复Modbus串口模式再重发。
                    if ((log指令内容.Contains("write_registers") || log指令内容.Contains("read_input_registers")) &&
                        !await 机械臂串口配置())
                    {
                        系统运行日志.警告("夹爪", "重连后配置失败", "停止重发夹爪指令");
                        return false;
                    }

                    Console.WriteLine("重连成功，重新发送指令: " + log指令内容);
                    await Task.Delay(100); // 稍作等待再发
                }
            }
            系统运行日志.警告("机械臂", "指令发送失败", $"重试3次仍失败；指令={log指令内容.Trim()}");
            return false;
        }

        // 261126-codex修改：滑台每次运动前重新查询机械臂位置，防止许可产生后机械臂被外部移动。
        public static async Task<bool> 确认滑台移动安全Async()
        {
            int[] 目标;
            string 状态;
            lock (安全状态锁)
            {
                目标 = 最近验证末点 == null ? null : (int[])最近验证末点.Clone();
                状态 = 最近安全状态;
                if (!允许滑台移动 || 目标 == null)
                {
                    系统运行日志.警告("安全联锁", "禁止滑台移动", 状态);
                    return false;
                }
            }

            bool 仍在安全点 = await 验证实际末点Async(目标);
            if (!仍在安全点) 设置滑台许可(false, null, "滑台移动前复检发现机械臂不在最近安全末点");
            系统运行日志.信息("安全联锁", "滑台移动前检查", $"结果={(仍在安全点 ? "通过" : "失败")}");
            return 仍在安全点;
        }

        private static async Task<bool> 验证实际末点Async(int[] 目标末点)
        {
            int 容差;
            if (!int.TryParse(Setting.ReadItem("机械臂到位允许误差"), out 容差) || 容差 < 0) 容差 = 100;
            int[] 实际 = await 机械臂点位查询();
            if (实际 == null || 实际.Length != 6)
            {
                系统运行日志.警告("机械臂", "末点验证失败", "无法读取六轴实际位置");
                return false;
            }

            for (int i = 0; i < 6; i++)
            {
                if (Math.Abs((long)实际[i] - 目标末点[i]) > 容差)
                {
                    系统运行日志.警告("机械臂", "末点验证失败", $"关节{i + 1}超差；目标={目标末点[i]}；实际={实际[i]}；容差={容差}");
                    return false;
                }
            }
            系统运行日志.信息("机械臂", "末点验证通过", $"目标=[{string.Join(",", 目标末点)}]；实际=[{string.Join(",", 实际)}]；容差={容差}");
            return true;
        }

        // 261126-codex修改：复位前实读六轴位置；若已经在零位则不重复执行倒序路径，同时重新建立滑台安全许可。
        public static async Task<bool> 确认当前安全点Async(int[] 目标点, string 安全点名称)
        {
            if (目标点 == null || 目标点.Length != 6) return false;
            bool 到位 = await 验证实际末点Async(目标点);
            设置滑台许可(到位, 到位 ? 目标点 : null,
                到位 ? $"机械臂已位于{安全点名称}，无需重复运行路径" : $"机械臂不在{安全点名称}");
            return 到位;
        }

        private static void 设置滑台许可(bool 许可, int[] 末点, string 原因)
        {
            lock (安全状态锁)
            {
                允许滑台移动 = 许可;
                最近验证末点 = 末点 == null ? null : (int[])末点.Clone();
                最近安全状态 = 原因;
            }
            系统运行日志.信息("安全联锁", 许可 ? "允许滑台移动" : "撤销滑台许可", 原因);
        }



        public static async Task<bool> 等待轨迹完成(int 最大等待秒 = 30)
        {
            if (!await 确保连接正常())
            {
                MessageBox.Show("机械臂未连接，尝试重连失败！");
                return false;
            }

            return await Task.Run(() =>
            {
                var buffer = new byte[1024];
                var 收到的字符串 = new StringBuilder();
                var startTime = DateTime.Now;
                var timeout = TimeSpan.FromSeconds(最大等待秒);

                while (DateTime.Now - startTime < timeout)
                {
                    try
                    {
                        if (tcp_流.DataAvailable)
                        {
                            int bytesRead = tcp_流.Read(buffer, 0, buffer.Length);
                            if (bytesRead > 0)
                            {
                                收到的字符串.Append(Encoding.UTF8.GetString(buffer, 0, bytesRead));

                                // 使用临时字符串处理
                                string 原始字符串 = 收到的字符串.ToString();
                                string[] 数据 = 原始字符串.Replace("\r\n", "\r").Split('\r');

                                // 清空构建器，保留最后一段（可能是未完整数据）
                                收到的字符串.Clear();

                                for (int i = 0; i < 数据.Length; i++)
                                {
                                    string item = 数据[i];
                                    if (string.IsNullOrWhiteSpace(item))
                                        continue;

                                    // 最后一段可能是残缺的 JSON，先保留，下一轮再处理
                                    if (i == 数据.Length - 1 && !item.TrimEnd().EndsWith("}"))
                                    {
                                        收到的字符串.Append(item);
                                        break;
                                    }

                                    if (item.Contains("current_trajectory_state"))
                                    {
                                        var 状态 = YdZt(item);
                                        if (状态 != null)
                                        {
                                            Console.WriteLine($"收到状态: trajectory_connect = {状态.trajectory_connect}");
                                            // 261127-codex修改：receive_state表示控制器是否仍在接收轨迹；最后一段结束后为False是正常现象，不能据此误判运动失败。
                                            // 轨迹层只判断“最后一段结束+轨迹状态正常”，随后机械臂运行()还会实读六轴末点作为最终安全确认。
                                            if (状态.trajectory_state && 状态.trajectory_connect == 0)
                                            {
                                                系统运行日志.信息("机械臂", "轨迹状态确认", $"receive_state={状态.receive_state}；state={状态.state}；device={状态.device}；trajectory_state={状态.trajectory_state}；trajectory_connect={状态.trajectory_connect}；等待六轴末点复核");
                                                return true;
                                            }
                                            if (状态.trajectory_connect == 0)
                                            {
                                                系统运行日志.警告("机械臂", "轨迹状态异常", $"receive_state={状态.receive_state}；state={状态.state}；trajectory_state={状态.trajectory_state}；device={状态.device}");
                                                return false;
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine("同步读取失败：" + ex.Message);
                        return false;
                    }

                    Thread.Sleep(50); // 避免CPU空转
                }

                Console.WriteLine("等待轨迹完成超时！");
                系统运行日志.警告("机械臂", "轨迹等待超时", $"最大等待秒={最大等待秒}");
                return false;
            });
        }

        public static async Task<bool> 机械臂串口配置()
        {
            if (!await 确保连接正常())
            {
                MessageBox.Show("机械臂未连接，尝试重连失败！");
                return false;
            }

            await 夹爪配置锁.WaitAsync();
            try
            {
                if (夹爪通信已配置) return true;
                for (int attempt = 1; attempt <= 3; attempt++)
                {
                    try
                    {
                        while (tcp_流.DataAvailable)
                        {
                            var 清理 = new byte[1024];
                            tcp_流.Read(清理, 0, 清理.Length);
                        }

                        string json = "{\"command\":\"set_modbus_mode\",\"port\":1,\"baudrate\":115200,\"timeout\":2}\r\n";
                        byte[] data = Encoding.UTF8.GetBytes(json);
                        await tcp_流.WriteAsync(data, 0, data.Length);
                        系统运行日志.信息("夹爪", "串口配置发送", $"第{attempt}次；port=1；baudrate=115200");

                        // 261126-codex修改：给控制器时间切换串口模式，再通过真实寄存器读取确认配置生效。
                        await Task.Delay(600);
                        if (await 测试夹爪通信Async())
                        {
                            夹爪通信已配置 = true;
                            系统运行日志.信息("夹爪", "串口配置完成", $"第{attempt}次配置后夹爪寄存器读取成功");
                            return true;
                        }
                    }
                    catch (Exception ex)
                    {
                        系统运行日志.异常("夹爪", $"第{attempt}次串口配置异常", ex);
                    }
                    await Task.Delay(800);
                }

                夹爪通信已配置 = false;
                系统运行日志.警告("夹爪", "串口配置失败", "连续3次配置后仍无法读取夹爪状态寄存器");
                return false;
            }
            finally
            {
                夹爪配置锁.Release();
            }
        }

        // 261126-codex修改：夹爪动作统一经过自动初始化；不再依赖人工进入点位界面点击配置。
        private static async Task<bool> 确保夹爪通信已配置Async()
        {
            if (!await 确保连接正常()) return false;
            return 夹爪通信已配置 || await 机械臂串口配置();
        }

        private static async Task<bool> 测试夹爪通信Async()
        {
            string json = "{\"command\":\"read_input_registers\",\"port\":1,\"address\":2000,\"device\":9}\r\n";
            byte[] data = Encoding.UTF8.GetBytes(json);
            await tcp_流.WriteAsync(data, 0, data.Length);

            var buffer = new byte[2048];
            var 收到的字符串 = new StringBuilder();
            DateTime 截止时间 = DateTime.Now.AddMilliseconds(3500);
            while (DateTime.Now < 截止时间)
            {
                // 261126-codex修改：配置回复和寄存器回复可能分包或连续到达，持续读取直到找到本次查询的匹配回复。
                if (!tcp_流.DataAvailable)
                {
                    await Task.Delay(30);
                    continue;
                }

                int bytesRead = await tcp_流.ReadAsync(buffer, 0, buffer.Length);
                if (bytesRead <= 0) return false;
                收到的字符串.Append(Encoding.UTF8.GetString(buffer, 0, bytesRead));

                string response = 收到的字符串.ToString();
                string[] 数据 = response.Replace("\r\n", "\r").Split('\r');
                for (int i = 0; i < 数据.Length - 1; i++)
                {
                    string item = 数据[i];
                    if (!item.Contains("read_input_registers")) continue;
                    try
                    {
                        夹爪返回状态 状态 = JzYd(item);
                        if (状态 != null)
                        {
                            系统运行日志.信息("夹爪", "通信自检", $"读取成功；原始状态={状态.data}");
                            return true;
                        }
                    }
                    catch (Exception ex)
                    {
                        系统运行日志.异常("夹爪", "通信自检解析失败", ex);
                    }
                }

                // 保留最后一个可能尚未收完整的JSON片段，避免TCP拆包造成误判。
                收到的字符串.Clear();
                收到的字符串.Append(数据[数据.Length - 1]);
            }
            系统运行日志.警告("夹爪", "通信自检超时", "未收到与read_input_registers匹配的完整回复");
            return false;
        }

        public static async Task<bool> 夹爪松开(int 夹爪位置 = 0, int 夹爪力矩 = 255)
        {
            try
            {
                if (!await 确保夹爪通信已配置Async())
                {
                    MessageBox.Show("夹爪串口自动配置或通信自检失败！");
                    return false;
                }

                string json = $"{{\"command\":\"write_registers\",\"port\":1,\"address\":1000,\"num\":3," +
                              $"\"data\":[0,9,{夹爪位置},0,50,{夹爪力矩}],\"device\":9}}\r\n";
                Console.WriteLine($"夹爪运行{json}");
                byte[] data = Encoding.UTF8.GetBytes(json);
                bool success = await 尝试发送并重连(json, data);
                if (!success) return false; // 261126-codex修改：发送失败时不得继续误判夹爪状态。
                //await tcp_流.WriteAsync(data, 0, data.Length);
                //Thread.Sleep(5000);
                // 清空缓冲区
                while (tcp_流.DataAvailable)
                {
                    var buffer = new byte[1024];
                    tcp_流.Read(buffer, 0, buffer.Length);
                }

                return await 获取夹爪状态("松开");
                //return true;
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 获取夹爪状态(string 目标夹爪状态, int 最大等待秒 = 30)
        {

            return await Task.Run(async () =>
            {
                var buffer = new byte[1024];
                var 收到的字符串 = new StringBuilder();
                var startTime = DateTime.Now;
                var timeout = TimeSpan.FromSeconds(最大等待秒);

                while (DateTime.Now - startTime < timeout)
                {
                    try
                    {
                        // 261126-codex修改：状态查询期间若发生重连，先恢复夹爪Modbus配置。
                        if (!await 确保夹爪通信已配置Async())
                        {
                            MessageBox.Show("夹爪通信自动恢复失败！");
                            return false;
                        }

                        // 发送读取寄存器的命令
                        string json = "{\"command\":\"read_input_registers\",\"port\":1,\"address\":2000,\"device\":9}\r\n";
                        byte[] data = Encoding.UTF8.GetBytes(json);
                        await tcp_流.WriteAsync(data, 0, data.Length);

                        await Task.Delay(200);

                        // 读取返回数据
                        // 261126-codex修改：使用带ReadTimeout的同步读取包装，避免遗留不可取消的ReadAsync占用流。
                        tcp_流.ReadTimeout = 2500;
                        int bytesRead = await Task.Run(() => tcp_流.Read(buffer, 0, buffer.Length));
                        if (bytesRead > 0)
                        {
                            string response = Encoding.UTF8.GetString(buffer, 0, bytesRead);
                            收到的字符串.Append(response);

                            // 使用临时字符串处理
                            string 原始字符串 = 收到的字符串.ToString();
                            string[] 数据 = 原始字符串.Replace("\r\n", "\r").Split('\r');

                            收到的字符串.Clear();

                            for (int i = 0; i < 数据.Length; i++)
                            {
                                string item = 数据[i];
                                if (string.IsNullOrWhiteSpace(item))
                                    continue;
                                Console.WriteLine($"夹爪数据{item}");
                                // 最后一段可能是残缺的 JSON，先保留，下一轮再处理
                                if (i == 数据.Length - 1 && !item.TrimEnd().EndsWith("}"))
                                {
                                    收到的字符串.Append(item);
                                    break;
                                }

                                if (item.Contains("read_input_registers"))
                                {
                                    var 夹爪状态 = JzYd(item);

                                    if (夹爪状态 != null)
                                    {
                                        Console.WriteLine($"夹爪状态: data={夹爪状态.data}");
                                        int 夹爪当前状态 = 夹爪状态.data >> 6;
                                        Console.WriteLine($"收到夹爪状态: read_input_registers = {夹爪当前状态}");
                                        switch (目标夹爪状态)
                                        {
                                            case "松开":
                                                if (夹爪当前状态 == 3)
                                                {
                                                    return true;
                                                }
                                                break;
                                            case "闭合":
                                                if (夹爪当前状态 == 2 || 夹爪当前状态 == 3)
                                                {
                                                    return true;
                                                }
                                                break;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    catch (IOException ex)
                    {
                        // 261126-codex修改：单次夹爪状态读取超时不立即判死，保留在30秒总时限内重试。
                        系统运行日志.警告("夹爪", "状态读取超时", ex.Message);
                        await Task.Delay(300);
                        continue;
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine("通信异常：" + ex.Message);
                        return false;
                    }

                    await Task.Delay(800);
                }

                Console.WriteLine("获取夹爪状态超时！");
                return false;
            });
        }

        public static async Task<bool> 夹爪夹住(int 夹爪位置 = 255, int 夹爪力矩 = 255)
        {
            try
            {
                if (!await 确保夹爪通信已配置Async())
                {
                    MessageBox.Show("夹爪串口自动配置或通信自检失败！");
                    return false;
                }

                string json = $"{{\"command\":\"write_registers\",\"port\":1,\"address\":1000,\"num\":3," +
                              $"\"data\":[0,9,{夹爪位置},0,50,{夹爪力矩}],\"device\":9}}\r\n";

                Console.WriteLine(json);
                byte[] data = Encoding.UTF8.GetBytes(json);
                bool success = await 尝试发送并重连(json, data);
                if (!success) return false; // 261126-codex修改：发送失败时不得继续查询状态。
                //await tcp_流.WriteAsync(data, 0, data.Length);

                while (tcp_流.DataAvailable)
                {
                    var buffer = new byte[1024];
                    tcp_流.Read(buffer, 0, buffer.Length);
                }

                return await 获取夹爪状态("闭合");
            }
            catch (Exception ex)
            {
                MessageBox.Show($"发送夹爪指令时发生错误: {ex.Message}");
                return false;
            }
        }

        private static 点位数据 ParseToolData(string json)
        {
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<点位数据>(json);
        }

        private static 运动状态 YdZt(string json)
        {
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<运动状态>(json);
        }

        private static 夹爪返回状态 JzYd(string json)
        {
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<夹爪返回状态>(json);
        }

        public class ArmState
        {
            public List<int> err { get; set; }
            public List<int> joint { get; set; }
            public List<int> pose { get; set; }
        }

        public class 点位数据
        {
            public string state { get; set; }
            public ArmState arm_state { get; set; }
        }

        public class 运动状态
        {
            public string command { get; set; }
            public bool receive_state { get; set; }
            public string state { get; set; }
            public bool trajectory_state { get; set; }
            public int device { get; set; }
            public int trajectory_connect { get; set; }
        }

        public class 夹爪返回状态
        {
            public string command { get; set; }
            public Int16 data { get; set; }
        }
    }
}
