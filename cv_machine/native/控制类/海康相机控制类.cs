using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using MvCamCtrl.NET;

namespace 自动化CV测试平台.控制类
{
    internal sealed class 相机拍照结果
    {
        public bool 成功 { get; set; }
        public string 图片路径 { get; set; }
        public string 错误信息 { get; set; }
    }

    /// <summary>
    /// 海康机器人 USB3/GigE 相机的单实例控制器。
    /// 使用软触发获取一帧并直接由 MVS SDK 保存为 PNG。
    /// </summary>
    internal static class 海康相机控制类
    {
        private static readonly SemaphoreSlim 相机锁 = new SemaphoreSlim(1, 1);
        private static MyCamera 相机;
        private static bool SDK已初始化;
        private static bool 已打开;
        private static bool 已取流;

        public static async Task<(bool 成功, string 错误)> 连接Async()
        {
            await 相机锁.WaitAsync();
            try
            {
                return await Task.Run(() => 连接内部());
            }
            finally
            {
                相机锁.Release();
            }
        }

        public static async Task<相机拍照结果> 软触发拍照Async(string 图片路径, int 超时毫秒)
        {
            await 相机锁.WaitAsync();
            try
            {
                return await Task.Run(() => 软触发拍照内部(图片路径, 超时毫秒));
            }
            finally
            {
                相机锁.Release();
            }
        }

        public static async Task 关闭Async()
        {
            await 相机锁.WaitAsync();
            try
            {
                await Task.Run(() => 关闭内部());
            }
            finally
            {
                相机锁.Release();
            }
        }

        private static (bool 成功, string 错误) 连接内部()
        {
            if (已打开 && 已取流 && 相机 != null)
            {
                return (true, string.Empty);
            }

            try
            {
                关闭内部();

                if (!SDK已初始化)
                {
                    int 初始化结果 = MyCamera.MV_CC_Initialize_NET();
                    if (初始化结果 != MyCamera.MV_OK)
                    {
                        return (false, 格式化错误("MVS SDK 初始化失败", 初始化结果));
                    }
                    SDK已初始化 = true;
                }

                var 设备列表 = new MyCamera.MV_CC_DEVICE_INFO_LIST();
                uint 设备类型 = MyCamera.MV_GIGE_DEVICE | MyCamera.MV_USB_DEVICE;
                int 枚举结果 = MyCamera.MV_CC_EnumDevices_NET(设备类型, ref 设备列表);
                if (枚举结果 != MyCamera.MV_OK)
                {
                    return (false, 格式化错误("枚举相机失败", 枚举结果));
                }
                if (设备列表.nDeviceNum == 0)
                {
                    return (false, "未发现海康工业相机");
                }

                int 设备索引 = 0;
                int.TryParse(Setting.ReadItem("相机设备索引"), out 设备索引);
                if (设备索引 < 0 || 设备索引 >= 设备列表.nDeviceNum)
                {
                    return (false, $"相机设备索引 {设备索引} 超出范围，当前发现 {设备列表.nDeviceNum} 台相机");
                }

                var 设备信息 = (MyCamera.MV_CC_DEVICE_INFO)Marshal.PtrToStructure(
                    设备列表.pDeviceInfo[设备索引],
                    typeof(MyCamera.MV_CC_DEVICE_INFO));

                相机 = new MyCamera();
                int 创建结果 = 相机.MV_CC_CreateDevice_NET(ref 设备信息);
                if (创建结果 != MyCamera.MV_OK)
                {
                    相机 = null;
                    return (false, 格式化错误("创建相机对象失败", 创建结果));
                }

                int 打开结果 = 相机.MV_CC_OpenDevice_NET();
                if (打开结果 != MyCamera.MV_OK)
                {
                    相机.MV_CC_DestroyDevice_NET();
                    相机 = null;
                    return (false, 格式化错误("打开相机失败", 打开结果));
                }
                已打开 = true;

                if (设备信息.nTLayerType == MyCamera.MV_GIGE_DEVICE)
                {
                    int 最佳包大小 = 相机.MV_CC_GetOptimalPacketSize_NET();
                    if (最佳包大小 > 0)
                    {
                        相机.MV_CC_SetIntValueEx_NET("GevSCPSPacketSize", 最佳包大小);
                    }
                }

                int 设置结果 = 相机.MV_CC_SetEnumValue_NET(
                    "AcquisitionMode",
                    (uint)MyCamera.MV_CAM_ACQUISITION_MODE.MV_ACQ_MODE_CONTINUOUS);
                if (设置结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false, 格式化错误("设置采集模式失败", 设置结果));
                }

                设置结果 = 相机.MV_CC_SetEnumValue_NET(
                    "TriggerMode",
                    (uint)MyCamera.MV_CAM_TRIGGER_MODE.MV_TRIGGER_MODE_ON);
                if (设置结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false, 格式化错误("启用触发模式失败", 设置结果));
                }

                设置结果 = 相机.MV_CC_SetEnumValue_NET(
                    "TriggerSource",
                    (uint)MyCamera.MV_CAM_TRIGGER_SOURCE.MV_TRIGGER_SOURCE_SOFTWARE);
                if (设置结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false, 格式化错误("设置软触发源失败", 设置结果));
                }

                // 加入曝光时间读取和设置代码
                float 曝光时间微秒 = 70000.0f;

                string 曝光时间配置 = Setting.ReadItem("相机曝光时间us");

                if (!string.IsNullOrWhiteSpace(曝光时间配置))
                {
                    if (!float.TryParse(
                        曝光时间配置,
                        System.Globalization.NumberStyles.Float,
                        System.Globalization.CultureInfo.InvariantCulture,
                        out 曝光时间微秒))
                    {
                        关闭内部();
                        return (false, $"相机曝光时间us配置无效：{曝光时间配置}");
                    }
                }

                if (曝光时间微秒 <= 0)
                {
                    关闭内部();
                    return (false, $"相机曝光时间必须大于0，当前配置：{曝光时间微秒} μs");
                }

                设置结果 = 相机.MV_CC_SetEnumValue_NET("ExposureAuto", 0);
                if (设置结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false, 格式化错误("关闭相机自动曝光失败", 设置结果));
                }

                设置结果 = 相机.MV_CC_SetFloatValue_NET(
                    "ExposureTime",
                    曝光时间微秒);

                if (设置结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false,
                        格式化错误(
                            $"设置相机曝光时间失败，目标值={曝光时间微秒} μs",
                            设置结果));
                }


                int 取流结果 = 相机.MV_CC_StartGrabbing_NET();
                if (取流结果 != MyCamera.MV_OK)
                {
                    关闭内部();
                    return (false, 格式化错误("相机开始取流失败", 取流结果));
                }
                已取流 = true;
                return (true, string.Empty);
            }
            catch (Exception ex)
            {
                关闭内部();
                return (false, "连接相机异常：" + ex.Message);
            }
        }

        private static 相机拍照结果 软触发拍照内部(string 图片路径, int 超时毫秒)
        {
            var 结果 = new 相机拍照结果 { 成功 = false, 图片路径 = 图片路径 };
            var 连接结果 = 连接内部();
            if (!连接结果.成功)
            {
                结果.错误信息 = 连接结果.错误;
                return 结果;
            }

            MyCamera.MV_FRAME_OUT 帧 = new MyCamera.MV_FRAME_OUT();
            bool 已获取帧 = false;
            try
            {
                string 目录 = Path.GetDirectoryName(图片路径);
                if (!string.IsNullOrWhiteSpace(目录))
                {
                    Directory.CreateDirectory(目录);
                }

                int 触发结果 = 相机.MV_CC_SetCommandValue_NET("TriggerSoftware");
                if (触发结果 != MyCamera.MV_OK)
                {
                    结果.错误信息 = 格式化错误("相机软触发失败", 触发结果);
                    关闭内部();
                    return 结果;
                }

                int 取图结果 = 相机.MV_CC_GetImageBuffer_NET(ref 帧, Math.Max(500, 超时毫秒));
                if (取图结果 != MyCamera.MV_OK)
                {
                    结果.错误信息 = 格式化错误("相机取图超时或失败", 取图结果);
                    关闭内部();
                    return 结果;
                }
                已获取帧 = true;

                var 保存参数 = new MyCamera.MV_SAVE_IMG_TO_FILE_PARAM
                {
                    enImageType = MyCamera.MV_SAVE_IAMGE_TYPE.MV_Image_Png,
                    enPixelType = 帧.stFrameInfo.enPixelType,
                    pData = 帧.pBufAddr,
                    nDataLen = 帧.stFrameInfo.nFrameLen,
                    nHeight = 帧.stFrameInfo.nHeight,
                    nWidth = 帧.stFrameInfo.nWidth,
                    nQuality = 8,
                    iMethodValue = 2,
                    pImagePath = 图片路径
                };

                int 保存结果 = 相机.MV_CC_SaveImageToFile_NET(ref 保存参数);
                if (保存结果 != MyCamera.MV_OK)
                {
                    结果.错误信息 = 格式化错误("保存相机图片失败", 保存结果);
                    return 结果;
                }

                结果.成功 = File.Exists(图片路径);
                结果.错误信息 = 结果.成功 ? string.Empty : "SDK 返回保存成功，但未找到输出图片";
                return 结果;
            }
            catch (Exception ex)
            {
                结果.错误信息 = "拍照异常：" + ex.Message;
                关闭内部();
                return 结果;
            }
            finally
            {
                if (已获取帧 && 相机 != null)
                {
                    相机.MV_CC_FreeImageBuffer_NET(ref 帧);
                }
            }
        }

        private static void 关闭内部()
        {
            try
            {
                if (相机 != null && 已取流)
                {
                    相机.MV_CC_StopGrabbing_NET();
                }
            }
            catch { }
            已取流 = false;

            try
            {
                if (相机 != null && 已打开)
                {
                    相机.MV_CC_CloseDevice_NET();
                }
            }
            catch { }
            已打开 = false;

            try
            {
                相机?.MV_CC_DestroyDevice_NET();
            }
            catch { }
            相机 = null;
        }

        private static string 格式化错误(string 消息, int 错误码)
        {
            return $"{消息}，MVS错误码=0x{错误码:X8}";
        }
    }
}
