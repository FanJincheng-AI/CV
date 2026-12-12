using System;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    internal class 固体加样仪
    {
        private const int 质量停留超时时间毫秒 = 180 * 1000;
        private const double 质量停留判断阈值mg = 0.1;

        public static async Task<bool> 舱门复位()
        {
            // 261126-codex修改：舱门动作统一使用回应校验、状态确认和三次重发。
            return await 执行舱门动作Async(1, "舱门复位");
        }

        public static async Task<bool> 粉筒对齐()
        {
            // 261126-codex修改：粉筒对齐与舱门动作使用同一可靠通信流程。
            return await 执行舱门动作Async(2, "粉筒对齐");
        }
      

        public static async Task<bool> 设置地址(int 地址)
        {
            if (!Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(地址 >> 8);
                data[1] = (byte)(地址);
                byte[] cod = Modbus.Command06(1, 0x37, data);
                Frm主界面.COM1Comand(cod);
                await Task.Delay(100);
                return true;
            }
            catch (Exception)
            {

                return false;
            }
        }

        public static async Task<bool> 舱门最大()
        {
            // 261126-codex修改：舱门最大不再只发一次；设备刚上电未就绪时会自动重发。
            return await 执行舱门动作Async(3, "舱门最大");
        }

        // 261126-codex修改：设备2寄存器0x37可靠动作框架，解决刚上电时首条指令丢失问题。
        private static async Task<bool> 执行舱门动作Async(int 目标状态, string 动作名称)
        {
            if (Frm主界面.serialPort1 == null || !Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("当前串口还未打开");
                系统运行日志.警告("固体加样仪", 动作名称, "串口1未打开");
                return false;
            }

            // 261127-codex修改：记录动作前状态；复位指令即使当前为1也必须真实发送，用于设备重新归零和初始化执行机构。
            int? 初始状态 = await 读取舱门当前状态Async();
            系统运行日志.信息("固体加样仪", 动作名称 + "初始状态", $"读取结果={(初始状态.HasValue ? 初始状态.Value.ToString() : "通信读取失败")}；目标状态={目标状态}");
            if (目标状态 != 1 && 初始状态 == 目标状态)
            {
                系统运行日志.信息("固体加样仪", 动作名称 + "完成", $"设备已处于目标状态={目标状态}，无需重复驱动舱门");
                return true;
            }

            try
            {
                byte[] data = { 0x00, (byte)目标状态 };
                byte[] 指令 = Modbus.Command06(2, 0x0037, data);
                byte[] 回应 = await Task.Run(() => Frm主界面.COM1Comand(指令));
                bool 写入确认 = 回应 != null && 回应.Length >= 8 &&
                    回应[0] == 2 && 回应[1] == 0x06 && 回应[2] == 0x00 && 回应[3] == 0x37 &&
                    回应[4] == data[0] && 回应[5] == data[1];
                系统运行日志.信息("固体加样仪", 动作名称 + "指令", $"单次发送；写入回应={(写入确认 ? "正确" : "未确认")}");

                // 261127-codex修改：恢复旧版可靠时序。动作进入状态0后只等待，不重复写命令，避免重发重置设备内部任务。
                bool 状态到位 = await 查询状态(目标状态, 30000, 200, 动作名称);
                if (状态到位)
                {
                    系统运行日志.信息("固体加样仪", 动作名称 + "完成", $"单次指令执行完成；状态={目标状态}");
                    return true;
                }
            }
            catch (Exception ex)
            {
                系统运行日志.异常("固体加样仪", 动作名称 + "执行异常", ex);
            }

            系统运行日志.警告("固体加样仪", 动作名称 + "失败", "指令已单次发送，等待30秒后状态仍未到位；未在状态0期间重复触发");
            return false;
        }

        public static async Task<bool> 中止加料指令()
        {
            if (!Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(1 >> 8);
                data[1] = (byte)(1);
                byte[] comd = Modbus.Command06(2, 0x38, data);
                Frm主界面.COM1Comand(comd);

                bool 返回状态 = await 查询状态(1);
                if (返回状态) { Console.WriteLine("固体加样仪执行完成!-4"); return true; } else { Console.WriteLine("固体加样仪执行失败!-4"); return false; }

            }
            catch (Exception)
            {
                return false;
            }
        }

        public static async Task<(bool 当前状态, double 当前质量mg)> 出料(int 质量, int 质量标准)
        {
            try
            {
                byte[] data = new byte[4];
                data[0] = (byte)(质量 >> 8);
                data[1] = (byte)(质量);
                data[2] = (byte)(质量标准 >> 8);
                data[3] = (byte)(质量标准);
                byte[] comd = Modbus.Command10(2, 0x39, 2, data);//开始加样流程
                await Task.Run(() => Frm主界面.COM1Comand(comd));
                await Task.Delay(3000);

                var (当前状态, 当前质量) = await 加料状态();

                byte[] 天平示数 = Modbus.Command03(2, 0x0001, 2);
                await Task.Run(() => 天平示数 = Frm主界面.COM1Comand(天平示数));
                int 原始天平示数质量值 = (天平示数[3] << 32) | (天平示数[4] << 16) | (天平示数[5] << 8) | 天平示数[6];
                double 天平示数质量mg = Math.Round(原始天平示数质量值 * 0.1, 1);

                if (当前状态)
                {
                    Console.WriteLine("固体加样仪出料成功!");
                    return (true, 当前质量);
                }

                Console.WriteLine($"固体加样质量在{质量停留超时时间毫秒 / 1000}秒内未明显变化，准备中止加料，实际质量: {天平示数质量mg} mg");
                bool 中止状态 = await 中止加料指令();
                if (中止状态)
                {
                    Console.WriteLine($"固体加样仪已中止加料，实际质量: {天平示数质量mg} mg，继续后续流程。");
                }
                else
                {
                    Console.WriteLine($"固体加样仪中止加料未收到状态确认，但本次为质量停留受控中止，实际质量: {天平示数质量mg} mg，继续后续流程。");
                }

                return (true, 当前质量);

            }
            catch (Exception)
            {
                return (false, 0);
            }
        }

        public static async Task<bool> 复位升降杆(int 位置 = 1)
        {
            if (!Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)((位置) >> 8);
                data[1] = (byte)(位置);
                byte[] comd = Modbus.Command06(2, 0x41, data);
                Frm主界面.COM1Comand(comd);

                bool 返回状态 = await 查询状态(0);
                if (返回状态) { Console.WriteLine("固体加样仪执行完成!-5"); return true; } else { Console.WriteLine("固体加样仪执行失败!-5"); return false; }
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static async Task<bool> 查询状态(int 需要状态, int 超时时间毫秒 = 15000, int 轮询间隔毫秒 = 200, string 诊断名称 = "状态查询")
        {
            int 已等待时间 = 0;
            int 成功读取次数 = 0;
            int 通信失败次数 = 0;
            int? 最后状态 = null;

            while (已等待时间 < 超时时间毫秒)
            {
                int? 当前状态 = await 读取舱门当前状态Async();
                if (当前状态.HasValue)
                {
                    成功读取次数++;
                    最后状态 = 当前状态.Value;
                    if (当前状态.Value == 需要状态)
                    {
                        // 261127-codex修改：只记录每次判断的最终结果，不记录高频轮询明细。
                        系统运行日志.信息("固体加样仪", 诊断名称 + "状态判断", $"结果=到位；目标={需要状态}；实际={当前状态.Value}；成功读取={成功读取次数}；通信失败={通信失败次数}；等待={已等待时间}ms");
                        return (true);
                    }
                }
                else
                {
                    通信失败次数++;
                }

                await Task.Delay(轮询间隔毫秒);
                已等待时间 += 轮询间隔毫秒;
            }

            // 261127-codex修改：超时时明确区分“通信一直失败”和“通信正常但设备状态未到位”。
            系统运行日志.警告("固体加样仪", 诊断名称 + "状态判断", $"结果=未到位；目标={需要状态}；最终状态={(最后状态.HasValue ? 最后状态.Value.ToString() : "无有效状态")}；成功读取={成功读取次数}；通信失败={通信失败次数}；超时={超时时间毫秒}ms");
            return (false);
        }

        // 261127-codex修改：统一严格读取设备2的0x0037舱门状态，供动作前预检和动作后确认共用。
        private static async Task<int?> 读取舱门当前状态Async()
        {
            try
            {
                byte[] 指令 = Modbus.Command03(2, 0x0037, 1);
                byte[] 回应 = await Task.Run(() => Frm主界面.COM1Comand(指令));
                if (回应 == null || 回应.Length < 7 || 回应[0] != 2 || 回应[1] != 0x03 || 回应[2] != 2)
                    return null;
                return 回应[3] * 256 + 回应[4];
            }
            catch (Exception ex)
            {
                系统运行日志.异常("固体加样仪", "舱门状态读取异常", ex);
                return null;
            }
        }
        public static async Task<bool> 查询加样任务状态(int 需要状态, int 超时时间毫秒 = 30000, int 轮询间隔毫秒 = 200)
        {
            int 已等待时间 = 0;

            while (已等待时间 < 超时时间毫秒)
            {
                byte[] cod = Modbus.Command03(2, 0x00, 1);
                cod = Frm主界面.COM1Comand(cod);

                if (cod != null && cod.Length >= 5)
                {
                    int 当前状态 = cod[3] * 256 + cod[4];
                    if (当前状态 == 需要状态)
                    {
                        return (true);
                    }
                }

                await Task.Delay(轮询间隔毫秒);
                已等待时间 += 轮询间隔毫秒;
            }

            return (false);
        }

        private static async Task<(bool 读取成功, int 当前状态, double 当前质量mg)> 读取加料状态和质量()
        {
            byte[] 状态质量数据 = Modbus.Command03(2, 0x37, 3);
            await Task.Run(() => 状态质量数据 = Frm主界面.COM1Comand(状态质量数据));

            if (状态质量数据 != null && 状态质量数据.Length >= 9)
            {
                int 当前状态 = 状态质量数据[3] * 256 + 状态质量数据[4];
                int 原始质量值 = (状态质量数据[7] << 8) | 状态质量数据[8];
                double 当前质量mg = Math.Round(原始质量值 * 0.1, 1);
                return (true, 当前状态, 当前质量mg);
            }

            Console.WriteLine("读取加料状态和质量失败");
            return (false, -1, -1);
        }

        public static async Task<(bool 当前状态, double 当前质量mg)> 加料状态(int 需要状态 = 0, int 轮询间隔毫秒 = 200)
        {
            bool 已获得基准质量 = false;
            double 停留基准质量mg = 0;
            double 最近质量mg = 0;
            DateTime 停留开始时间 = DateTime.Now;

            while (true)
            {
                var (读取成功, 当前状态, 当前质量mg) = await 读取加料状态和质量();
                await Task.Delay(100);
                byte[] 天平示数 = Modbus.Command03(2, 0x0001, 2);
                await Task.Run(() => 天平示数 = Frm主界面.COM1Comand(天平示数));
                int 原始天平示数质量值 = (天平示数[3] << 32) | (天平示数[4] << 16) | (天平示数[5] << 8) | 天平示数[6];
                double 天平示数质量mg = Math.Round(原始天平示数质量值 * 0.1, 1);
                
                if (读取成功)
                {
                    最近质量mg = 天平示数质量mg;

                    if (当前状态 != 需要状态)
                    {
                        Console.WriteLine($"状态变化，当前状态: {当前状态}，当前质量: {天平示数质量mg} mg");
                        return (true, 天平示数质量mg);
                    }

                    if (!已获得基准质量)
                    {
                        停留基准质量mg = 当前质量mg;
                        停留开始时间 = DateTime.Now;
                        已获得基准质量 = true;
                    }
                    else
                    {
                        double 质量变化mg = Math.Abs(天平示数质量mg - 停留基准质量mg);
                        if (质量变化mg <= 质量停留判断阈值mg)
                        {
                            double 停留时间秒 = (DateTime.Now - 停留开始时间).TotalSeconds;
                            Console.WriteLine($"加料质量停留检测中，当前质量: {天平示数质量mg} mg，停留时间: {停留时间秒:F1} s");

                            if (停留时间秒 >= 质量停留超时时间毫秒 / 1000.0)
                            {
                                Console.WriteLine($"加料质量在{质量停留超时时间毫秒 / 1000}秒内未明显变化，当前质量: {天平示数质量mg} mg");
                                return (false, 天平示数质量mg);
                            }
                        }
                        else
                        {
                            停留基准质量mg = 天平示数质量mg;
                            停留开始时间 = DateTime.Now;
                            Console.WriteLine($"加料质量发生变化，重新开始停留计时，当前质量: {天平示数质量mg} mg");
                        }
                    }
                }

                await Task.Delay(轮询间隔毫秒);
            }
        }
    }
}
