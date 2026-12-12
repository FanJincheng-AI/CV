using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    public class 清洗模块控制
    {

        public static async Task<bool> 打开清洗模块()
        {
            if (!Frm主界面.serialPort3.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(0 >> 8);
                data[1] = (byte)(0);
                byte[] comb = Modbus.Command06(1, 0x00, data);
                Frm主界面.COM3Comand(comb);

                await Task.Delay(100);
                return true;
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 关闭清洗模块()
        {
            if (!Frm主界面.serialPort3.IsOpen) { MessageBox.Show("当前串口还未打开"); return false; }
            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(1 >> 8);
                data[1] = (byte)(1);
                byte[] comb = Modbus.Command06(1, 0x00, data);
                Frm主界面.COM3Comand(comb);

                await Task.Delay(100);
                return true;
            }
            catch (Exception) { return false; }
        }
    }
}
