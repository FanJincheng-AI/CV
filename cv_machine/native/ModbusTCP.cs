using System;

namespace 自动化CV测试平台
{
    public class Moubus_TCP
    {
        /// <summary>
        /// Modbus通讯01指令(仅用于智控系统项目)
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        public byte[] Command01(int identification, int deviceNo, UInt16 addr, UInt16 data)
        {
            byte[] sendBuffer = new byte[12];

            sendBuffer[0] = (byte)(identification >> 8);     //事务标识高字节
            sendBuffer[1] = (byte)identification;         //事务标识低字节

            sendBuffer[2] = 0x00;     //协议
            sendBuffer[3] = 0x00;     //协议

            sendBuffer[4] = 0x00;     //长度高字节
            sendBuffer[5] = 0x06;     //长度低字节

            sendBuffer[6] = (byte)deviceNo;     //设备号
            sendBuffer[7] = 0x01;         //命令码

            sendBuffer[8] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[9] = (byte)addr;         //地址低字节

            sendBuffer[10] = (byte)(data >> 8);   //数据高字节
            sendBuffer[11] = (byte)data;          //数据低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯03指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        static public byte[] Command03(int identification, int deviceNo, UInt16 addr, UInt16 cnt)
        {

            byte[] sendBuffer = new byte[12];

            sendBuffer[0] = (byte)(identification >> 8);     //事务标识高字节
            sendBuffer[1] = (byte)identification;         //事务标识低字节

            sendBuffer[2] = 0x00;     //协议
            sendBuffer[3] = 0x00;     //协议

            sendBuffer[4] = 0x00;     //长度高字节
            sendBuffer[5] = 0x06;     //长度低字节

            sendBuffer[6] = (byte)deviceNo;     //设备号
            sendBuffer[7] = 0x03;         //命令码

            sendBuffer[8] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[9] = (byte)addr;         //地址低字节

            sendBuffer[10] = (byte)(cnt >> 8);  //寄存器数量高字节
            sendBuffer[11] = (byte)cnt;         //寄存器数量低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯03指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        static public byte[] Dommand03(int deviceNo, UInt16 addr, UInt16 cnt)
        {

            byte[] sendBuffer = new byte[6];

            sendBuffer[0] = (byte)deviceNo;     //设备号
            sendBuffer[1] = 0x03;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(cnt >> 8);  //寄存器数量高字节
            sendBuffer[5] = (byte)cnt;         //寄存器数量低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯04指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        public byte[] Command04(int identification, int deviceNo, UInt16 addr, UInt16 cnt)
        {
            byte[] sendBuffer = new byte[12];

            sendBuffer[0] = (byte)(identification >> 8);     //事务标识高字节
            sendBuffer[1] = (byte)identification;         //事务标识低字节

            sendBuffer[2] = 0x00;     //协议
            sendBuffer[3] = 0x00;     //协议

            sendBuffer[4] = 0x00;     //长度高字节
            sendBuffer[5] = 0x06;     //长度低字节

            sendBuffer[6] = (byte)deviceNo;     //设备号
            sendBuffer[7] = 0x04;         //命令码

            sendBuffer[8] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[9] = (byte)addr;         //地址低字节

            sendBuffer[10] = (byte)(cnt >> 8);  //寄存器数量高字节
            sendBuffer[11] = (byte)cnt;         //寄存器数量低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯05指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="data">寄存器数据</param>
        /// <returns>指令数组</returns>
        public byte[] Command05(int identification, int deviceNo, UInt16 addr, UInt16 data)
        {

            byte[] sendBuffer = new byte[12];

            sendBuffer[0] = (byte)(identification >> 8);     //事务标识高字节
            sendBuffer[1] = (byte)identification;         //事务标识低字节

            sendBuffer[2] = 0x00;     //协议
            sendBuffer[3] = 0x00;     //协议

            sendBuffer[4] = 0x00;     //长度高字节
            sendBuffer[5] = 0x06;     //长度低字节

            sendBuffer[6] = (byte)deviceNo;     //设备号
            sendBuffer[7] = 0x05;         //命令码

            sendBuffer[8] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[9] = (byte)addr;         //地址低字节

            sendBuffer[10] = (byte)(data >> 8);  //寄存器数据高字节
            sendBuffer[11] = (byte)data;         //寄存器数据低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯06指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备号/param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="data">寄存器数据</param>
        /// <returns>指令数组</returns>
        static public byte[] Command06(int identification, int deviceNo, UInt16 addr, UInt16 data)
        {

            byte[] sendBuffer = new byte[12];

            sendBuffer[0] = (byte)(identification >> 8);    //事务标识高字节
            sendBuffer[1] = (byte)identification;           //事务标识低字节

            sendBuffer[2] = 0x00;                           //协议
            sendBuffer[3] = 0x00;                           //协议

            sendBuffer[4] = 0x00;                           //长度高字节
            sendBuffer[5] = 0x06;                           //长度低字节

            sendBuffer[6] = (byte)deviceNo;                 //设备号
            sendBuffer[7] = 0x06;                           //命令码

            sendBuffer[8] = (byte)(addr >> 8);              //地址高字节
            sendBuffer[9] = (byte)addr;                     //地址低字节

            sendBuffer[10] = (byte)(data >> 8);             //寄存器数据高字节
            sendBuffer[11] = (byte)data;                    //寄存器数据低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯06指令
        /// </summary>
        /// <param name="deviceNo">设备号/param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="data">寄存器数据</param>
        /// <returns>指令数组</returns>
        static public byte[] Dommand06(int deviceNo, UInt16 addr, UInt16 data)
        {

            byte[] sendBuffer = new byte[6];

            sendBuffer[0] = (byte)deviceNo;                 //设备号
            sendBuffer[1] = 0x06;                           //命令码

            sendBuffer[2] = (byte)(addr >> 8);              //地址高字节
            sendBuffer[3] = (byte)addr;                     //地址低字节

            sendBuffer[4] = (byte)(data >> 8);             //寄存器数据高字节
            sendBuffer[5] = (byte)data;                    //寄存器数据低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯10指令
        /// </summary>
        /// <param name="identification">事务标识</param>
        /// <param name="deviceNo">设备号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <param name="data">数据数组</param>
        /// <returns>指令数组</returns>
        static public byte[] Command10(int identification, int deviceNo, UInt16 addr, UInt16 cnt, byte[] data)
        {

            byte[] sendBuffer = new byte[data.Length + 13];

            sendBuffer[0] = (byte)(identification >> 8);     //事务标识高字节
            sendBuffer[1] = (byte)identification;         //事务标识低字节

            sendBuffer[2] = 0x00;     //协议
            sendBuffer[3] = 0x00;     //协议

            sendBuffer[4] = 0x00;     //长度高字节
            sendBuffer[5] = 0x06;     //长度低字节

            sendBuffer[6] = (byte)deviceNo;     //设备号
            sendBuffer[7] = 0x10;         //命令码

            sendBuffer[8] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[9] = (byte)addr;         //地址低字节

            sendBuffer[10] = (byte)(cnt >> 8);   //寄存器数量高字节
            sendBuffer[11] = (byte)cnt;          //寄存器数量低字节

            sendBuffer[12] = (byte)(cnt * 2);

            Array.Copy(data, 0, sendBuffer, 13, data.Length);

            return sendBuffer;
        }

        /// <summary>
        /// ModBus校验
        /// </summary>
        /// <param name="byteData">byte数组</param>
        /// <param name="offset">数组起始位置</param>
        /// <param name="cnt">字节数</param>
        /// <returns>生成的CRC数组</returns>
        static public byte[] ModBusCRC(byte[] data, int offset, int cnt)
        {
            UInt16 wCrc = 0xFFFF;
            byte[] CRC = new byte[2];

            for (int i = 0; i < cnt; i++)
            {
                wCrc ^= Convert.ToUInt16(data[i + offset]);
                for (int j = 0; j < 8; j++)
                {
                    if ((wCrc & 0x0001) == 1)
                    {
                        wCrc >>= 1;
                        wCrc ^= 0xA001;//异或多项式
                    }
                    else
                    {
                        wCrc >>= 1;
                    }
                }
            }

            CRC[1] = (byte)((wCrc & 0xFF00) >> 8);//CRC低位
            CRC[0] = (byte)(wCrc & 0x00FF);//CRC高位

            return CRC;
        }
    }
}

