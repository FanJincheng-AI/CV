using System;

namespace 自动化CV测试平台
{
    public class Modbus
    {

        /// <summary>
        /// Modbus通讯01指令(仅用于智控系统项目)
        /// </summary>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        public byte[] Command01(int deviceNo, UInt16 addr, UInt16 data)
        {
            byte[] sendBuffer = new byte[8];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x01;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(data >> 8);   //长度高字节
            sendBuffer[5] = (byte)data;          //长度低字节

            crc = ModBusCRC(sendBuffer, 0, 6);
            sendBuffer[6] = crc[0];             //CRC校验高字节
            sendBuffer[7] = crc[1];             //CRC校验低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯03指令
        /// </summary>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        static public byte[] Command03(int deviceNo, UInt16 addr, UInt16 cnt)
        {
            byte[] sendBuffer = new byte[8];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x03;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(cnt >> 8);   //寄存器数量高字节
            sendBuffer[5] = (byte)cnt;          //寄存器数量低字节

            crc = ModBusCRC(sendBuffer, 0, 6);
            sendBuffer[6] = crc[0];             //CRC校验高字节
            sendBuffer[7] = crc[1];             //CRC校验低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯04指令
        /// </summary>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        public byte[] Command04(int deviceNo, UInt16 addr, UInt16 cnt)
        {
            byte[] sendBuffer = new byte[8];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x04;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(cnt >> 8);   //长度高字节
            sendBuffer[5] = (byte)cnt;          //长度低字节

            crc = ModBusCRC(sendBuffer, 0, 6);
            sendBuffer[6] = crc[0];             //CRC校验高字节
            sendBuffer[7] = crc[1];             //CRC校验低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯05指令(仅用于智控系统项目)
        /// </summary>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        public byte[] Command05(int deviceNo, UInt16 addr, UInt16 cnt, byte[] data)
        {
            byte[] sendBuffer = new byte[8];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x05;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(cnt >> 8);   //长度高字节
            sendBuffer[5] = (byte)cnt;          //长度低字节

            crc = ModBusCRC(sendBuffer, 0, 6);
            sendBuffer[6] = crc[0];             //CRC校验高字节
            sendBuffer[7] = crc[1];             //CRC校验低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯06指令
        /// </summary>
        /// <param name="deviceNo">设备编号/param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <returns>指令数组</returns>
        static public byte[] Command06(int deviceNo, UInt16 addr, byte[] data)
        {
            byte[] sendBuffer = new byte[8];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x06;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = data[0];        //寄存器数据高字节
            sendBuffer[5] = data[1];          //寄存器数据低字节

            crc = ModBusCRC(sendBuffer, 0, 6);
            sendBuffer[6] = crc[0];             //CRC校验高字节
            sendBuffer[6 + 1] = crc[1];             //CRC校验低字节

            return sendBuffer;
        }

        /// <summary>
        /// Modbus通讯10指令
        /// </summary>
        /// <param name="deviceNo">设备编号</param>
        /// <param name="addr">寄存器地址</param>
        /// <param name="cnt">寄存器个数</param>
        /// <param name="data">数据数组</param>
        /// <returns>指令数组</returns>
        static public byte[] Command10(int deviceNo, UInt16 addr, UInt16 cnt, byte[] data)
        {
            byte[] sendBuffer = new byte[data.Length + 9];
            byte[] crc = new byte[2];

            sendBuffer[0] = (byte)deviceNo;     //设备编号
            sendBuffer[1] = (byte)0x10;         //命令码

            sendBuffer[2] = (byte)(addr >> 8);  //地址高字节
            sendBuffer[3] = (byte)addr;         //地址低字节

            sendBuffer[4] = (byte)(cnt >> 8);   //寄存器数量高字节
            sendBuffer[5] = (byte)cnt;          //寄存器数量低字节

            sendBuffer[6] = (byte)(cnt * 2);

            Array.Copy(data, 0, sendBuffer, 7, data.Length);

            crc = ModBusCRC(sendBuffer, 0, 7 + cnt * 2);
            sendBuffer[7 + cnt * 2] = crc[0];             //CRC校验高字节
            sendBuffer[7 + cnt * 2 + 1] = crc[1];             //CRC校验低字节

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
