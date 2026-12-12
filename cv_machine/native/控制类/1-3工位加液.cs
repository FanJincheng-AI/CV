using System;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台.控制类
{
    internal class _1_3工位加液
    {

        public static async Task 孔位(string 地址, string 孔位)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return; }
            try
            {
                string data = $"/{地址}I{孔位}R\r\n";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
            }
            catch (Exception) { }
        }

        public static async Task<bool> 单液量设置(string 地址, string 孔位, string 液量)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            try
            {
                string data = $"/{地址}I{孔位}A{int.Parse(液量) * 2400}I6A0R\r\n";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));

                return await 获取状态(地址);
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 抽液(string 地址, string 孔位, string 液量)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            try
            {
                string data = $"/{地址}I{孔位}A{double.Parse(液量) * 2400}R\r\n";
                Console.WriteLine($"抽液0.5ml{data}");
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));

                return await 获取状态(地址);
            }
            catch (Exception) { return false; }
        }
        public static async Task<bool> 排液(string 地址, string 孔位)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            try
            {
                string data = $"/{地址}I{孔位}A0R\r\n";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));

                return await 获取状态(地址);
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 多液量设置(string 地址, string 抽孔位, string 液量, string 排孔位)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            try
            {
                string data = $"/{地址}I{抽孔位}A{double.Parse(液量) * 2400}I{排孔位}A0R\r\n";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));

                return await 获取状态(地址);
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 复位(string 地址)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            try
            {
                await 单舵机旋转("3", 0);
                string data = $"/{地址}ZR\r\n";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
                return await 获取状态(地址);
            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 多复位(string 地址)
        {
            if (!Frm主界面.serialPort2.IsOpen) { MessageBox.Show("串口未打开"); return false; }
            string data = $"/{地址}ZR\r\n";
            await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
            return await 获取状态(地址);
        }

        public static async Task<bool> 单舵机旋转(string 地址, int 旋转角度)
        {
            if (!Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("串口未打开");
                return false;
            }

            if (!int.TryParse(地址, out int int地址))
            {
                Console.WriteLine($"舵机地址格式错误：{地址}");
                return false;
            }

            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(旋转角度 >> 8);
                data[1] = (byte)(旋转角度);
                byte[] cod = Modbus.Command06(int地址, 0x11, data);
                Frm主界面.COM1Comand(cod);

                await Task.Delay(1000);
                Console.WriteLine($"已发送旋转命令：角度={旋转角度}");
                return true;
            }
            catch (Exception ex)
            {
                Console.WriteLine($"舵机旋转异常：{ex.Message}");
                return false;
            }
        }

        public static async Task<bool> 多舵机旋转(string 地址, int 旋转角度)
        {
            if (!Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("串口未打开");
                return false;
            }

            if (!int.TryParse(地址, out int int地址))
            {
                Console.WriteLine($"舵机地址格式错误：{地址}");
                return false;
            }

            try
            {
                byte[] data = new byte[2];
                data[0] = (byte)(旋转角度 >> 8);
                data[1] = (byte)(旋转角度);
                byte[] cod = Modbus.Command06(int地址, 0x10, data);
                Frm主界面.COM1Comand(cod);

                await Task.Delay(1000);
                Console.WriteLine($"已发送旋转命令：角度={旋转角度}");
                return true;
            }
            catch (Exception ex)
            {
                Console.WriteLine($"舵机旋转异常：{ex.Message}");
                return false;
            }
        }

        public static async Task<bool> 舵机升降(int 步数, int 速度 = 300, int 最高速度 = 5000, int 加速时间 = 250, int 容差 = 50)
        {
            if (!Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("串口未打开");
                return false;
            }
            try
            {
                byte[] data = new byte[12];
                data[0] = (byte)(步数 >> 24);
                data[1] = (byte)(步数 >> 16);
                data[2] = (byte)(步数 >> 8);
                data[3] = (byte)(步数);

                data[4] = (byte)(速度 >> 8);
                data[5] = (byte)(速度);

                data[6] = (byte)(最高速度 >> 8);
                data[7] = (byte)(最高速度);

                data[8] = (byte)(加速时间 >> 8);
                data[9] = (byte)(加速时间);

                data[10] = (byte)(容差 >> 8);
                data[11] = (byte)(容差);

                byte[] cod = Modbus.Command10(5, 0x10, (ushort)(data.Length / 2), data);
                Frm主界面.COM1Comand(cod);

                return await 获取升降电机状态();
            }
            catch (Exception ex)
            {
                Console.WriteLine($"舵机旋转异常：{ex.Message}");
                return false;
            }
        }

        public static async Task<bool> 置于0点()
        {
            if (!Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("串口未打开");
                return false;
            }
            try
            {
                byte[] data = new byte[12];
                data[0] = (byte)(0 >> 24);
                data[1] = (byte)(0 >> 16);
                data[2] = (byte)(0 >> 8);
                data[3] = (byte)(0);

                byte[] cod = Modbus.Command10(5, 0x10, (ushort)(data.Length / 2), data);
                Frm主界面.COM1Comand(cod);

                await Task.Delay(1000);
                return true;
            }
            catch (Exception) { return false; }
        }


        public static async Task<bool> 获取升降电机状态()
        {
            if (!Frm主界面.serialPort1.IsOpen)
            {
                MessageBox.Show("串口未打开");
                return false;
            }
            try
            {
                while (true)
                {
                    await Task.Delay(500);
                    byte[] 查询状态 = Modbus.Command03(5, 0x00, 1);
                    查询状态 = Frm主界面.COM1Comand(查询状态);
                    if (查询状态.Length != 0)
                    {
                        int 当前状态 = 查询状态[3] * 256 + 查询状态[4];
                        Console.WriteLine($"升降电机的状态{当前状态}");
                        if (当前状态 == 0 || 当前状态 == 4)
                        {
                            Console.WriteLine("升降到达指定位置");
                            return true;
                        }
                    }
                }

            }
            catch (Exception) { return false; }
        }

        public static async Task<bool> 获取状态(string 地址, int 超时时间毫秒 = 10000)
        {
            // 检查串口是否打开
            if (!Frm主界面.serialPort2.IsOpen)
            {
                Console.WriteLine("串口未打开");
                return false;
            }

            try
            {
                while (true)
                {
                    string 命令 = $"/{地址}Q\r\n";
                    Frm主界面.serialPort2.DiscardInBuffer(); // 清空输入缓冲区
                    Frm主界面.serialPort2.Write(命令);       // 发送查询命令

                    StringBuilder 响应拼接 = new StringBuilder();
                    DateTime 开始时间 = DateTime.Now;

                    while ((DateTime.Now - 开始时间).TotalMilliseconds < 超时时间毫秒)
                    {
                        await Task.Delay(50); // 等待数据到达

                        int 可读字节数 = Frm主界面.serialPort2.BytesToRead;
                        if (可读字节数 > 0)
                        {
                            byte[] buffer = new byte[可读字节数];
                            Frm主界面.serialPort2.Read(buffer, 0, buffer.Length);
                            string 片段 = Encoding.ASCII.GetString(buffer);
                            响应拼接.Append(片段);

                            if (响应拼接.ToString().Contains("\r\n"))
                            {
                                break; // 收到结束符，认为完整响应
                            }
                        }
                    }

                    string 完整响应 = 响应拼接.ToString().Trim();
                    //Console.WriteLine($"[状态查询] 地址 {地址} 返回：{完整响应}");

                    // 状态判断
                    if (完整响应.Contains("`"))
                    {
                        return true;
                    }
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"[状态查询] 异常：{ex.Message}");
            }

            return false;
        }
    }
}
