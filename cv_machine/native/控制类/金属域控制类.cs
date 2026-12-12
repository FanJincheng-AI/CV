using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    internal class 金属域控制类
    {
        public static async Task<bool> 设置温度(int 目标温度)
        {
            if (!Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(目标温度 >> 8);
                data[1] = (byte)(目标温度);
                byte[] comb = Modbus.Command06(4, 0x20, data);
                Frm主界面.COM1Comand(comb);

                await Task.Delay(100);
                return true;
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 设置转速(int 目标转速)
        {
            if (!Frm主界面.serialPort1.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(目标转速 >> 8);
                data[1] = (byte)(目标转速);
                byte[] comb = Modbus.Command06(4, 0x22, data);
                Frm主界面.COM1Comand(comb);

                await Task.Delay(100);
                return true;

            }
            catch (Exception)
            {
                return false;
            }
        }

        public static async Task<Dictionary<string, int>> 获取状态()
        {
            Dictionary<string, int> 当前状态 = new Dictionary<string, int>();

            if (!Frm主界面.serialPort1.IsOpen)
            {
                Console.WriteLine("串口未打开");
                return null;
            }

            try
            {
                byte[] 命令 = Modbus.Command03(4, 0x21, 3);
                byte[] 返回状态 = Frm主界面.COM1Comand(命令);

                await Task.Delay(200);

                if (返回状态 != null && 返回状态.Length >= 9)
                {
                    int 当前温度 = 返回状态[3] * 256 + 返回状态[4];
                    int 运行状态 = 返回状态[7] * 256 + 返回状态[8];

                    当前状态["当前温度"] = 当前温度;
                    当前状态["运行状态"] = 运行状态;

                    Console.WriteLine($"获取成功：温度={当前温度}，状态={运行状态}");
                }
                else
                {
                    Console.WriteLine("返回数据无效或长度不足");
                }

                return 当前状态;
            }
            catch (Exception ex)
            {
                Console.WriteLine("获取状态异常：" + ex.Message);
                return null;
            }
        }
    }
}
