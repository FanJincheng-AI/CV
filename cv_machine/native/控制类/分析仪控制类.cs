using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using ECCore;

namespace 自动化CV测试平台.控制类
{
    internal class 分析仪控制类
    {
        public static ElecMachines m_Instance = new ElecMachines();
        public static string m_InterfaceRootFolder;
        public static async Task<bool> 连接设备()
        {
            m_InterfaceRootFolder = AppDomain.CurrentDomain.BaseDirectory + "DHInterface";
            bool isSuccess = m_Instance.Init(m_InterfaceRootFolder);

            if (!isSuccess)
            {
                return false;
            }
            else
            {
                return true;
            }
        }

        public static async Task<List<string>> 获取号机()
        {
            try
            {
                List<string> nameList = new List<string>();
                if (m_Instance != null)
                {
                    int[] lstId = m_Instance.GetMachineId();
                    await Task.Delay(100);
                    Dictionary<int, string> idNameMap = new Dictionary<int, string>();

                    foreach (int id in lstId)
                    {
                        string name = id.ToString() + "号机";
                        idNameMap[id] = name;
                        nameList.Add(name);
                    }
                }
                else
                {
                    MessageBox.Show("请先连接设备!");
                }
                return nameList;

            }
            catch (Exception) { return null; }
        }


        /// <summary>
        /// 通过线程启动实验
        /// </summary>
        /// <param name="experimentType">要启动的实验类型</param>
        /// <param name="machineId">要启动的机号</param>
        /// <param name="experimentName">要启动的实验名称</param>
        public static void StartExperimentByThread(ExperimentType experimentType, int machineId, 分析仪参数 分析仪参数, string experimentName = "")
        {
            if (string.IsNullOrEmpty(experimentName))
            {
                experimentName = experimentType.ToString();
            }

            var 参数包 = new 实验参数包
            {
                实验类型 = experimentType,
                实验名称 = experimentName,
                机号 = machineId,
                分析仪参数 = 分析仪参数
            };

            //(2)这里开启一个线程来开始实验,这样不卡主线程
            //(3)这里注意下，在StartExperiment方法里面不要做和界面相关的操作，如果要做请用Dispatcher,就像StartExperiment方法的最后一样

            Thread thread = new Thread(StartExperiment);
            thread.Name = "开始实验线程---->" + machineId + "号机---->" + experimentType;
            thread.IsBackground = true;
            thread.Start(参数包);
        }

        /// <summary>
        /// 使用旧版单通道接口直接启动多圈循环伏安实验，并将 DLL 返回的错误信息交给调用方。
        /// 该方法不再额外创建线程，便于上层精确控制多个通道之间的启动间隔。
        /// 空字符串表示启动命令已被 DLL 接受。
        /// </summary>
        public static string 启动多圈循环伏安(int machineId, 分析仪参数 参数)
        {
            if (m_Instance == null)
            {
                return "分析仪未初始化";
            }
            if (参数 == null)
            {
                return "分析仪参数为空";
            }

            try
            {
                return m_Instance.Start_Circle_Voltammetry_Multi_New(
                    参数.电位间隔,
                    参数.是否使用初始电位,
                    参数.开始电位,
                    参数.开始电位的参考类型,
                    参数.顶点电位1,
                    参数.顶点电位1参考类型,
                    参数.顶点电位2,
                    参数.顶点电位2参考类型,
                    参数.是否使用最终电位,
                    参数.最终电位,
                    参数.最终电位参考类型,
                    参数.扫描速率,
                    参数.扫描圈数,
                    参数.电压量程是否自动,
                    参数.电压量程,
                    参数.电流量程是否自动,
                    参数.电流量程,
                    参数.电压滤波是否自动,
                    参数.电压滤波,
                    参数.电流滤波是否自动,
                    参数.电流滤波,
                    machineId,
                    参数.静置时间);
            }
            catch (Exception ex)
            {
                return "启动分析仪实验异常：" + ex.Message;
            }
        }


        /// <summary>
        /// 启动实验
        /// </summary>
        /// <param name="experimentTypeObj"></param>
        public static void StartExperiment(object obj)
        {
            实验参数包 参数包 = obj as 实验参数包;

            if (参数包 == null)
            {
                MessageBox.Show("启动实验的实验参数包为空,已经停止实验");
                return;
            }

            ExperimentType experimentType = 参数包.实验类型;
            string experimentName = 参数包.实验名称;
            int machineId = 参数包.机号;
            分析仪参数 分析仪参数 = 参数包.分析仪参数;

            string strErrorMessage = "";

            //根据实验类型创建对应的实验参数
            switch (experimentType)
            {
                case ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight:
                    {
                        //(1)是否使用初始电位
                        bool IsUseInitialPotential = 分析仪参数.是否使用初始电位;
                        //(2)开始电位
                        float InitialPotential = 分析仪参数.开始电位;
                        //(3)开始电位的参考类型，这里为Ref,也可以设置为VSType.VSOCType
                        int InitialPotentialVSType = 分析仪参数.开始电位的参考类型;

                        //(4)顶点电位1
                        float TopPotential1 = 分析仪参数.顶点电位1;
                        //(5)顶点电位1的参考类型，这里为Ref,也可以设置为VSType.VSOCType
                        int TopPotential1VSType = 分析仪参数.顶点电位1参考类型;
                        //(6)顶点电位2
                        float TopPotential2 = 分析仪参数.顶点电位2;
                        //(7)顶点电位2的参考类型，这里为Ref,也可以设置为VSType.VSOCType
                        int TopPotential2VSType = 分析仪参数.顶点电位2参考类型;

                        //(8)是否使用最终电位
                        bool IsUseFinallyPotential = 分析仪参数.是否使用最终电位;
                        //(9)最终电位
                        float FinallyPotential = 分析仪参数.最终电位;
                        //(10)最终电位的参考类型，这里为Ref,也可以设置为VSType.VSOCType
                        int FinallyPotentialVSType = 分析仪参数.最终电位参考类型;

                        //(11)扫描速率
                        float ScanRate = 分析仪参数.扫描速率;
                        //(12)扫描圈数
                        int CycleCount = 分析仪参数.扫描圈数;
                        //(13)这里电压量程设置为自动了,也可以指定为非自动,自动是1,非自动是0,下同
                        int isVoltageRandAuto = 分析仪参数.电压量程是否自动;
                        string VoltageRand = 分析仪参数.电压量程;
                        //(14)这里电流量程设置为自动了,也可以指定为非自动,自动是1,非自动是0,下同
                        int isCurrentRandAuto = 分析仪参数.电流量程是否自动;
                        string currentRand = 分析仪参数.电流量程;
                        //(15)这里电压滤波器设置为自动了,也可以指定为非自动,自动是1,非自动是0,下同
                        int isVoltageFilterAuto = 分析仪参数.电压滤波是否自动;
                        string VoltageFilter = 分析仪参数.电压滤波;
                        //(16)这里电流滤波器设置为自动了,也可以指定为非自动,自动是1,非自动是0,下同
                        int isCurrentFilterAuto = 分析仪参数.电流滤波是否自动;
                        string currentFilter = 分析仪参数.电流滤波;
                        //(17)静置时间
                        float delayTime = 分析仪参数.静置时间;
                        //(18)电位间隔
                        float volateInterval = 分析仪参数.电位间隔;

                        //(18)IR补偿(无用)
                        int isIRBuChang = 0;

                        strErrorMessage = m_Instance.Start_Circle_Voltammetry_Multi_New(volateInterval,
                            IsUseInitialPotential, InitialPotential, InitialPotentialVSType,
                            TopPotential1, TopPotential1VSType, TopPotential2, TopPotential2VSType,
                            IsUseFinallyPotential, FinallyPotential, FinallyPotentialVSType,
                            ScanRate, CycleCount, isVoltageRandAuto, VoltageRand, isCurrentRandAuto, currentRand,
                            isVoltageFilterAuto, VoltageFilter, isCurrentFilterAuto, currentFilter, machineId, delayTime);
                    }
                    break;
            }
        }


        /// <summary>
        /// 显示某通道数据，并返回 Time/E/I 数据
        /// </summary>
        /// <param name="selectMachineId">设备 ID</param>
        /// <returns>(time[], e[], i[])，若无数据返回 null</returns>
        public static async Task<(float[] time, float[] e, float[] i)> ShowExperimentDataAsync(int selectMachineId)
        {
            await Task.Yield();

            int resultDataType = m_Instance.GetResultDataType(selectMachineId);
            float[] data = m_Instance.GetData(resultDataType, selectMachineId);

            if (data == null || data.Length == 0)
                return (null, null, null);

            if (resultDataType == 1)
            {
                float[] timeData = m_Instance.SplitData(data, 3, 0);
                float[] eData = m_Instance.SplitData(data, 3, 1);
                float[] iData = m_Instance.SplitData(data, 3, 2);

                return (timeData, eData, iData);
            }

            if (m_Instance.IsOverLoad())
            {
                Console.WriteLine("过载了");
            }

            return (null, null, null);
        }

        public static bool 是否正在实验(int machineId)
        {
            return m_Instance != null && m_Instance.IsExperimenting(machineId);
        }

        public static async Task<bool> 停止并等待Async(int machineId, int timeoutMilliseconds = 10000)
        {
            if (m_Instance == null) return false;

            try
            {
                if (m_Instance.IsExperimenting(machineId))
                {
                    m_Instance.StopExperiment(machineId);
                }

                DateTime 截止时间 = DateTime.Now.AddMilliseconds(timeoutMilliseconds);
                while (m_Instance.IsExperimenting(machineId) && DateTime.Now < 截止时间)
                {
                    await Task.Delay(200);
                }
                return !m_Instance.IsExperimenting(machineId);
            }
            catch (Exception ex)
            {
                Console.WriteLine($"停止设备【{machineId}】实验失败：{ex.Message}");
                return false;
            }
        }
    }
    public class 实验参数包
    {
        public ExperimentType 实验类型 { get; set; }
        public string 实验名称 { get; set; }
        public int 机号 { get; set; }
        public 分析仪参数 分析仪参数 { get; set; }
    }
}
