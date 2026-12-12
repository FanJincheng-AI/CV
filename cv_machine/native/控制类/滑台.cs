using System;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    internal class 滑台
    {
        public static async Task<bool> 设置位置(int 目标位置, int 圈内位置, bool 执行机械臂安全联锁 = true)
        {
            // 261126-codex修改：自动流程必须验证上一机械臂安全末点；人工点位示教可显式跳过起始点匹配，但仍完整验证滑台闭环到位。
            if (执行机械臂安全联锁 && !await 机械臂控制类.确认滑台移动安全Async())
            {
                Priorityqueue.暂停("滑台移动前机械臂路径或安全末点验证未通过，请人工复检机械臂位置");
                return false;
            }
            if (!执行机械臂安全联锁)
                系统运行日志.信息("滑台", "人工点位示教", "人工设置界面跳过机械臂已知起始点匹配；仍执行滑台到位闭环验证");
            // 261126-codex修改：限制寄存器和圈内脉冲范围，防止溢出产生意外目标位置。
            if (目标位置 < 0 || 目标位置 > UInt16.MaxValue || 圈内位置 < 0 || 圈内位置 >= 10000)
            {
                系统运行日志.警告("滑台", "目标拒绝", $"圈数={目标位置}；圈内脉冲={圈内位置}；合法范围=0..65535圈、0..9999脉冲");
                Priorityqueue.暂停("滑台目标位置超出安全范围");
                return false;
            }
            if (Frm主界面.serialPort1 == null || !Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                //写入圈数
                byte[] data = new byte[2];
                data[0] = (byte)(目标位置 >> 8);
                data[1] = (byte)(目标位置);
                byte[] comd = Modbus.Command06(1, 0x0205, data);
                if (!await 写寄存器并确认Async(comd, 0x0205, data)) return 滑台失败("写入整圈数失败");

                //写入圈内数
                byte[] 圈内 = new byte[2];
                圈内[0] = (byte)(圈内位置 >> 8);
                圈内[1] = (byte)(圈内位置);
                byte[] 圈内命令 = Modbus.Command06(1, 0x0206, 圈内);
                if (!await 写寄存器并确认Async(圈内命令, 0x0206, 圈内)) return 滑台失败("写入圈内脉冲失败");

                //移动前置于0
                byte[] bytes = new byte[] { 0x00, 0x00 };
                byte[] cmob = Modbus.Command06(1, 0x011F, bytes);
                if (!await 写寄存器并确认Async(cmob, 0x011F, bytes)) return 滑台失败("清除移动触发失败");

                data[0] = 0x00;
                data[1] = 0x30;
                //开始移动
                byte[] comb = Modbus.Command06(1, 0x011F, data);
                if (!await 写寄存器并确认Async(comb, 0x011F, data)) return 滑台失败("启动移动失败");

                // 261126-codex修改：只记录动作和最终判断，不记录高频速度轮询。
                系统运行日志.信息("滑台", "移动开始", $"目标={目标位置}圈+{圈内位置}脉冲");

                // 261126-codex修改：依据P100S寄存器同时判断定位完成、报警、速度和实际绝对位置。
                long 目标指令脉冲 = (long)目标位置 * 10000L + 圈内位置;
                // 261126-codex修改：0x1018/1019返回编码器反馈脉冲，不是位置指令脉冲；现场33圈反馈约-4325376=-33×131072。
                long 目标反馈脉冲 = 指令脉冲转换为反馈脉冲(目标指令脉冲);
                系统运行日志.信息("滑台", "目标单位换算", $"指令脉冲={目标指令脉冲}；反馈目标={目标反馈脉冲}");
                return await 等待动作完成Async("移动", 目标反馈脉冲);
            }
            catch (Exception ex)
            {
                系统运行日志.异常("滑台", "移动异常", ex);
                return false;
            }
        }

        public static async Task<bool> 回原点()
        {
            // 261126-codex修改：回原点同样属于滑台移动，必须执行机械臂安全联锁。
            if (!await 机械臂控制类.确认滑台移动安全Async())
            {
                Priorityqueue.暂停("滑台回原点前机械臂安全末点验证未通过，请人工复检");
                return false;
            }
            if (Frm主界面.serialPort1 == null || !Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                // 261126-codex修改：回零前先采集0x100F光电原点输入，后续必须验证传感器实际有效。
                bool? 回零前原点传感器 = await 读取原点传感器状态Async();
                if (!回零前原点传感器.HasValue)
                {
                    return 滑台失败("回原点前无法读取0x100F原点传感器状态");
                }
                系统运行日志.信息("滑台", "回零前原点传感器", $"状态={(回零前原点传感器.Value ? "有效" : "无效")}");

                byte[] data = new byte[2];
                data[0] = (byte)(1 >> 8);
                data[1] = (byte)(1);

                byte[] comd = Modbus.Command06(1, 0x011F, data);
                if (!await 写寄存器并确认Async(comd, 0x011F, data)) return 滑台失败("发送回原点指令失败");
                系统运行日志.信息("滑台", "回原点开始", "指令值=1");

                // 261126-codex修改：原点目标为0，必须同时满足定位完成位、无报警、速度为0和绝对位置到零。
                return await 等待动作完成Async("回原点", 0L, true, 回零前原点传感器);
            }
            catch (Exception ex)
            {
                系统运行日志.异常("滑台", "回原点异常", ex);
                return false;
            }
        }

        public static async Task<int?> 查询速度()
        {
            if (Frm主界面.serialPort1 == null || !Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return null; }
            int? data = null;
            try
            {
                byte[] comd = Modbus.Command03(1, 0x1000, 1);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    data = ((int)comd[3] * 256 + (int)comd[4]);
                }
                await Task.Delay(200);
                return data;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 261126-codex修改：P100S闭环完成判断。0x1010 bit2=定位完成、bit1=报警；0x1018/1019=32位绝对位置。
        private static async Task<bool> 等待动作完成Async(string 动作, long 目标绝对脉冲, bool 验证原点传感器 = false, bool? 初始原点传感器 = null)
        {
            int 超时秒;
            if (!int.TryParse(Setting.ReadItem("滑台运动超时秒"), out 超时秒) || 超时秒 <= 0) 超时秒 = 60;
            int 位置容差;
            if (!int.TryParse(Setting.ReadItem("滑台到位允许误差脉冲"), out 位置容差) || 位置容差 < 0) 位置容差 = 10;
            int 报警输出有效电平;
            // 261126-codex修改：P3-21=3的ALM输出通常为正常时导通、报警时断开；现场0x1010=0x001F且0x1013=0证实bit1=1不是报警。
            if (!int.TryParse(Setting.ReadItem("滑台报警输出有效电平"), out 报警输出有效电平) || (报警输出有效电平 != 0 && 报警输出有效电平 != 1)) 报警输出有效电平 = 0;

            DateTime 开始时间 = DateTime.Now;
            bool 原点传感器曾有效 = 初始原点传感器 == true;
            await Task.Delay(300);
            while (DateTime.Now - 开始时间 < TimeSpan.FromSeconds(超时秒))
            {
                bool? 当前原点传感器 = null;
                if (验证原点传感器)
                {
                    当前原点传感器 = await 读取原点传感器状态Async();
                    if (当前原点传感器 == true) 原点传感器曾有效 = true;
                }

                UInt16? 输出状态 = await 读取单寄存器Async(0x1010);
                if (输出状态.HasValue)
                {
                    bool 报警输出位 = (输出状态.Value & 0x0002) != 0;
                    bool 定位完成 = (输出状态.Value & 0x0004) != 0;
                    UInt16? 报警代码 = await 读取单寄存器Async(0x1013);
                    // 261126-codex修改：同时检查可配置的ALM输出极性与当前报警代码，避免把“正常导通”误判为报警。
                    bool 报警 = (报警输出位 ? 1 : 0) == 报警输出有效电平 || (报警代码.HasValue && 报警代码.Value != 0);
                    if (报警)
                    {
                        return 滑台失败($"{动作}检测到驱动器报警；输出状态=0x{输出状态.Value:X4}；ALM位={(报警输出位 ? 1 : 0)}；配置报警电平={报警输出有效电平}；报警代码={(报警代码.HasValue ? $"0x{报警代码.Value:X4}" : "读取失败")}");
                    }

                    if (定位完成)
                    {
                        int? 当前速度 = await 查询速度();
                        long? 实际位置 = await 读取实际绝对位置Async();
                        if (当前速度.HasValue && 当前速度.Value == 0 && 实际位置.HasValue)
                        {
                            long 误差 = Math.Abs(实际位置.Value - 目标绝对脉冲);
                            bool 传感器验证通过 = !验证原点传感器 || (原点传感器曾有效 && 当前原点传感器 == true);
                            if (误差 <= 位置容差 && 传感器验证通过)
                            {
                                系统运行日志.信息("滑台", 动作 + "完成", $"输出状态=0x{输出状态.Value:X4}；实际位置={实际位置.Value}；目标位置={目标绝对脉冲}；误差={误差}脉冲；原点传感器={(验证原点传感器 ? "有效" : "不适用")}；耗时={(DateTime.Now - 开始时间).TotalSeconds:F2}秒");
                                return true;
                            }
                        }
                    }
                }
                await Task.Delay(150);
            }

            UInt16? 最终状态 = await 读取单寄存器Async(0x1010);
            int? 最终速度 = await 查询速度();
            long? 最终位置 = await 读取实际绝对位置Async();
            bool? 最终原点传感器 = 验证原点传感器 ? await 读取原点传感器状态Async() : null;
            return 滑台失败($"{动作}超时；超时={超时秒}秒；输出状态={(最终状态.HasValue ? $"0x{最终状态.Value:X4}" : "读取失败")}；速度={(最终速度.HasValue ? 最终速度.Value.ToString() : "读取失败")}；实际位置={(最终位置.HasValue ? 最终位置.Value.ToString() : "读取失败")}；目标位置={目标绝对脉冲}；原点传感器={(验证原点传感器 ? (最终原点传感器.HasValue ? (最终原点传感器.Value ? "有效" : "无效") : "读取失败") : "不适用")}");
        }

        // 261126-codex修改：读取0x100F输入端子状态；输入位和有效电平可按现场接线配置。
        private static async Task<bool?> 读取原点传感器状态Async()
        {
            int 输入位;
            if (!int.TryParse(Setting.ReadItem("滑台原点传感器输入位"), out 输入位) || 输入位 < 0 || 输入位 > 15) 输入位 = 0;
            int 有效电平;
            if (!int.TryParse(Setting.ReadItem("滑台原点传感器有效电平"), out 有效电平) || (有效电平 != 0 && 有效电平 != 1)) 有效电平 = 1;

            UInt16? 输入状态 = await 读取单寄存器Async(0x100F);
            if (!输入状态.HasValue) return null;
            int 位值 = (输入状态.Value >> 输入位) & 0x01;
            return 位值 == 有效电平;
        }

        // 261126-codex修改：将PA11位置指令单位换算为编码器实际位置单位，方向和每圈反馈数均可按现场配置。
        private static long 指令脉冲转换为反馈脉冲(long 指令脉冲)
        {
            int 每圈指令脉冲;
            if (!int.TryParse(Setting.ReadItem("滑台每圈指令脉冲"), out 每圈指令脉冲) || 每圈指令脉冲 <= 0) 每圈指令脉冲 = 10000;
            int 每圈反馈脉冲;
            if (!int.TryParse(Setting.ReadItem("滑台每圈反馈脉冲"), out 每圈反馈脉冲) || 每圈反馈脉冲 <= 0) 每圈反馈脉冲 = 131072;
            int 反馈方向;
            if (!int.TryParse(Setting.ReadItem("滑台反馈方向"), out 反馈方向) || (反馈方向 != 1 && 反馈方向 != -1)) 反馈方向 = -1;
            return (long)Math.Round(指令脉冲 * (double)每圈反馈脉冲 / 每圈指令脉冲) * 反馈方向;
        }

        // 261126-codex修改：读取P100S单个保持寄存器并严格校验设备号、功能码和字节数。
        private static async Task<UInt16?> 读取单寄存器Async(UInt16 地址)
        {
            UInt16[] 数据 = await 读取寄存器Async(地址, 1);
            return 数据 == null ? (UInt16?)null : 数据[0];
        }

        // 261126-codex修改：0x1018为低16位、0x1019为高16位，组合为有符号32位绝对位置。
        private static async Task<long?> 读取实际绝对位置Async()
        {
            UInt16[] 数据 = await 读取寄存器Async(0x1018, 2);
            if (数据 == null) return null;
            UInt32 原始值 = ((UInt32)数据[1] << 16) | 数据[0];
            return unchecked((Int32)原始值);
        }

        private static async Task<UInt16[]> 读取寄存器Async(UInt16 地址, UInt16 数量)
        {
            byte[] 指令 = Modbus.Command03(1, 地址, 数量);
            byte[] 回应 = await Task.Run(() => Frm主界面.COM1Comand(指令));
            int 数据字节数 = 数量 * 2;
            if (回应 == null || 回应.Length < 5 + 数据字节数 || 回应[0] != 1 || 回应[1] != 0x03 || 回应[2] != 数据字节数)
            {
                return null;
            }

            var 结果 = new UInt16[数量];
            for (int i = 0; i < 数量; i++)
            {
                结果[i] = (UInt16)((回应[3 + i * 2] << 8) | 回应[4 + i * 2]);
            }
            return 结果;
        }

        // 261126-codex修改：校验Modbus 06回应必须回显设备号、功能码、地址和值。
        private static async Task<bool> 写寄存器并确认Async(byte[] 指令, UInt16 地址, byte[] 值)
        {
            byte[] 回应 = await Task.Run(() => Frm主界面.COM1Comand(指令));
            bool 正确 = 回应 != null && 回应.Length >= 8 &&
                回应[0] == 1 && 回应[1] == 0x06 &&
                回应[2] == (byte)(地址 >> 8) && 回应[3] == (byte)地址 &&
                回应[4] == 值[0] && 回应[5] == 值[1];
            系统运行日志.信息("滑台", "寄存器写入判断", $"地址=0x{地址:X4}；值={值[0]:X2}{值[1]:X2}；结果={(正确 ? "成功" : "失败")}");
            return 正确;
        }

        // 261126-codex修改：滑台异常统一记录并暂停流程。
        private static bool 滑台失败(string 原因)
        {
            系统运行日志.警告("滑台", "动作失败", 原因);
            Priorityqueue.暂停("滑台动作失败：" + 原因);
            return false;
        }
    }
}
