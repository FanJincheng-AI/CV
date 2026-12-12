using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using ECCore;
using 自动化CV测试平台.控制类;
using static 自动化CV测试平台.Frm机械臂设置;

namespace 自动化CV测试平台
{
    public partial class Frm主界面 : Form
    {
        public static System.IO.Ports.SerialPort serialPort1;
        // 261126-codex修改：串口1同时连接滑台和固体加样仪，必须保证一问一答事务不可交叉。
        private static readonly object COM1事务锁 = new object();
        public static System.IO.Ports.SerialPort serialPort2;
        public static System.IO.Ports.SerialPort serialPort3;//清洗模块串口
        public static NetworkStream tcp_流;
        public static int idsn = 0;
        public static Dictionary<string, Dictionary<string, string>> dictionary = new Dictionary<string, Dictionary<string, string>>();
        public static Dictionary<string, 分析仪参数> 分析仪参数设置 = new Dictionary<string, 分析仪参数>();
        public static Dictionary<string, List<单工位数据>> 单工位参数 = new Dictionary<string, List<单工位数据>>();
        public static Dictionary<string, List<Dictionary<string, double>>> 固体加样仪参数记录 = new Dictionary<string, List<Dictionary<string, double>>>();

        private 样粉瓶点位控制类 样品瓶点位控制类 = new 样粉瓶点位控制类();
        private 金属域点位控制类 金属域孔位控制类 = new 金属域点位控制类();
        private Label lb自动流程状态;
        private Button btn暂停自动流程;
        private Button btn恢复自动流程;

        // 每次完整自动流程启动时生成一次
        // 本次流程中的所有视觉检查共用这个批次号
        private string 当前批处理批次号 = "";

        // ======================================================
        // 当前批处理内部的“三通道批次序号”
        // 12个样品时依次为：1、2、3、4
        // ======================================================
        private int 当前三通道批次序号 = 0;

        public string 三工位一号样粉瓶编号 = null;
        public string 三工位二号样粉瓶编号 = null;
        public string 三工位三号样粉瓶编号 = null;

        [DllImport("user32.dll")]
        public static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        public static extern int SendMessage(IntPtr hWnd, int Msg, int wParam, int lParam);

        const int WM_NCLBUTTONDOWN = 0xA1;
        const int HT_CAPTION = 0x2;

        public Frm主界面()
        {
            InitializeComponent();
            初始化自动流程控制();
            if (CVRemote.OperatorControl.StopLatched) { lb连接状态.Text = "停止锁存中：未重新连接设备"; return; }
            Shown += (sender, args) => BeginInvoke(new Action(初始化设备连接));
        }

        private void 初始化设备连接()
        {
            if (IsDisposed || !Visible || CVRemote.OperatorControl.StopLatched) return;
            if (!CVRemote.DesktopRuntime.Interactive()) { lb连接状态.Text = "桌面未解锁：未连接设备"; return; }
            Refresh();
            //串口1打开
            String com = Setting.ReadItem("串口号1");
            try
            {
                serialPort1 = new System.IO.Ports.SerialPort();
                serialPort1.BaudRate = 115200;
                serialPort1.PortName = com;
                serialPort1.Open();
            }
            catch (Exception) { lb连接状态.Text = "串口1打开失败"; }
            //串口2打开
            String comd = Setting.ReadItem("移液模组串口号");
            try
            {
                serialPort2 = new System.IO.Ports.SerialPort();
                serialPort2.BaudRate = 9600;
                serialPort2.PortName = comd;
                serialPort2.Open();
            }
            catch (Exception) { lb连接状态.Text = "移液模组串口号打开失败"; }

            try
            {
                serialPort3 = new System.IO.Ports.SerialPort();
                serialPort3.BaudRate = 38400;
                serialPort3.PortName = "COM8";
                serialPort3.Open();
            }
            catch (Exception) { lb连接状态.Text = "清洗模块串口号打开失败"; }

            Task.Run(async () =>
            {
                bool 连接状态 = await 机械臂控制类.机械臂连接_TCP();
                if (!连接状态) { 自动化CV测试平台.HumanUi.LocalNotice("机械臂连接失败!"); return; }
                // 261126-codex修改：机械臂连接后立即自动配置夹爪串口并实读验证，取消人工配置依赖。
                bool 夹爪初始化状态 = await 机械臂控制类.机械臂串口配置();
                if (!夹爪初始化状态) { 自动化CV测试平台.HumanUi.LocalNotice("夹爪自动配置失败，开始运行时将再次重试并在失败时暂停！"); }
            });

            Task.Run(async () =>
            {
                bool 连接设备状态 = await 分析仪控制类.连接设备();
                if (!连接设备状态) { 自动化CV测试平台.HumanUi.LocalNotice("连接设备未成功"); return; } else { Console.WriteLine("分析仪连接成功"); }

            });

            Task.Run(async () =>
            {
                var 相机连接结果 = await 海康相机控制类.连接Async();
                if (!相机连接结果.成功)
                {
                    Console.WriteLine("相机启动连接失败，将在检查点自动重连：" + 相机连接结果.错误);
                }
            });
        }

        /// <summary>
        /// 在主界面顶部建立自动流程状态、暂停和人工恢复入口。
        /// 控件使用代码创建，避免改变原有设备示意图和设计器资源。
        /// </summary>
        private void 初始化自动流程控制()
        {
            var 流程控制面板 = new FlowLayoutPanel
            {
                Name = "pl自动流程控制",
                AutoSize = false,
                BackColor = System.Drawing.Color.FromArgb(235, 245, 245, 245),
                BorderStyle = BorderStyle.FixedSingle,
                FlowDirection = FlowDirection.LeftToRight,
                Location = new System.Drawing.Point(360, 8),
                Padding = new Padding(7, 4, 7, 4),
                Size = new System.Drawing.Size(650, 43),
                WrapContents = false,
                // 窗口尺寸变化时保持在顶部
                Anchor = AnchorStyles.Top | AnchorStyles.Left
            };

            lb自动流程状态 = new Label
            {
                AutoEllipsis = true,
                AutoSize = false,
                Font = new System.Drawing.Font("微软雅黑", 9.5F),
                ForeColor = System.Drawing.Color.DimGray,
                Margin = new Padding(0, 5, 8, 0),
                Size = new System.Drawing.Size(380, 28),
                Text = "自动流程：空闲"
            };

            btn暂停自动流程 = new Button
            {
                Enabled = true,
                Font = new System.Drawing.Font("微软雅黑", 9F),
                Margin = new Padding(0, 0, 6, 0),
                Size = new System.Drawing.Size(88, 32),
                Text = "暂停流程",
                UseVisualStyleBackColor = true
            };
            btn暂停自动流程.Click += btn暂停自动流程_Click;

            btn恢复自动流程 = new Button
            {
                Enabled = false,
                Font = new System.Drawing.Font("微软雅黑", 9F),
                Margin = new Padding(0),
                Size = new System.Drawing.Size(88, 32),
                Text = "确认并复检",
                UseVisualStyleBackColor = true
            };
            btn恢复自动流程.Click += btn恢复自动流程_Click;

            流程控制面板.Controls.Add(lb自动流程状态);
            流程控制面板.Controls.Add(btn暂停自动流程);
            流程控制面板.Controls.Add(btn恢复自动流程);
            panel1.Controls.Add(流程控制面板);
            流程控制面板.BringToFront();

            Priorityqueue.状态变化 += Priorityqueue_状态变化;
            Priorityqueue.任务异常 += Priorityqueue_任务异常;
            FormClosed += Frm主界面_FormClosed;
            刷新自动流程状态(
                Priorityqueue.已暂停 ? 任务队列状态.暂停中 : 任务队列状态.空闲,
                Priorityqueue.暂停原因);
        }

        private void btn暂停自动流程_Click(object sender, EventArgs e)
        {
            HumanUi.Pause();
        }

        private void btn恢复自动流程_Click(object sender, EventArgs e)
        {
            if (!Priorityqueue.已暂停)
            {
                return;
            }

            string 原因 = Priorityqueue.暂停原因;
            DialogResult 确认结果 = MessageBox.Show(
                $"当前暂停原因：{原因}\r\n\r\n" +
                "请确认现场异常已经处理完成。恢复后将保留已完成步骤，并从尚未完成的任务继续；" +
                // 261126-codex修改：第二次视觉失败时，本次确认代表人工安全放行，提示文字与新流程保持一致。
                "若当前处于视觉检查点，程序会按暂停原因执行复检或人工安全放行。\r\n\r\n确认恢复吗？",
                "恢复自动流程",
                MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning,
                MessageBoxDefaultButton.Button2);

            if (确认结果 == DialogResult.Yes)
            {
                HumanUi.ResumeAfterRecheck();
            }
        }

        private void Priorityqueue_状态变化(任务队列状态 状态, string 原因)
        {
            if (IsDisposed || Disposing)
            {
                return;
            }

            if (InvokeRequired)
            {
                BeginInvoke(new Action(() => 刷新自动流程状态(状态, 原因)));
                return;
            }

            刷新自动流程状态(状态, 原因);
        }

        private void Priorityqueue_任务异常(Exception ex)
        {
            if (IsDisposed || Disposing)
            {
                return;
            }

            Action 显示异常 = () => 自动化CV测试平台.HumanUi.LocalNotice(
                "自动任务发生异常，流程已暂停。\r\n\r\n" + ex.Message,
                "自动流程异常",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);

            if (InvokeRequired)
            {
                BeginInvoke(显示异常);
            }
            else
            {
                显示异常();
            }
        }

        private void 刷新自动流程状态(任务队列状态 状态, string 原因)
        {
            if (lb自动流程状态 == null)
            {
                return;
            }

            if (CVRemote.OperatorControl.StopLatched)
            {
                lb自动流程状态.Text = "现场停止已锁存；全部设备停止尚未确认";
                lb自动流程状态.ForeColor = System.Drawing.Color.DarkRed;
                btn暂停自动流程.Enabled = false; btn恢复自动流程.Enabled = false; return;
            }
            switch (状态)
            {
                case 任务队列状态.运行中:
                    lb自动流程状态.Text = $"自动流程：运行中（待执行 {Priorityqueue.待执行任务数} 项）";
                    lb自动流程状态.ForeColor = System.Drawing.Color.DarkGreen;
                    btn暂停自动流程.Enabled = true;
                    btn恢复自动流程.Enabled = false;
                    break;
                case 任务队列状态.暂停中:
                    lb自动流程状态.Text = "自动流程：已暂停 - " + 原因;
                    lb自动流程状态.ForeColor = System.Drawing.Color.DarkRed;
                    btn暂停自动流程.Enabled = false;
                    btn恢复自动流程.Enabled = true;
                    break;
                default:
                    lb自动流程状态.Text = "自动流程：空闲";
                    lb自动流程状态.ForeColor = System.Drawing.Color.DimGray;
                    btn暂停自动流程.Enabled = true;
                    btn恢复自动流程.Enabled = false;
                    break;
            }

            lb自动流程状态.Tag = 原因;
        }

        private async void Frm主界面_FormClosed(object sender, FormClosedEventArgs e)
        {
            Priorityqueue.状态变化 -= Priorityqueue_状态变化;
            Priorityqueue.任务异常 -= Priorityqueue_任务异常;
            await 海康相机控制类.关闭Async();
        }

        private void btn机械臂_Click(object sender, EventArgs e)
        {
            Frm机械臂 frm = new Frm机械臂();
            frm.ShowDialog();
        }

        private void btn滑台_Click(object sender, EventArgs e)
        {
            Frm滑台 frm = new Frm滑台();
            frm.ShowDialog();
        }

        private void pl关闭_Click(object sender, EventArgs e)
        {
            this.Close();
        }

        private void pl最小化_Click(object sender, EventArgs e)
        {
            this.WindowState = FormWindowState.Minimized;
        }

        private void tim时间_Tick(object sender, EventArgs e)
        {
            lb时间.Text = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        }

        private void pl机械臂_Click(object sender, EventArgs e)
        {
            Frm机械臂 frm = new Frm机械臂();
            frm.ShowDialog();
        }

        private void pl滑台_Click(object sender, EventArgs e)
        {
            Frm滑台 frm = new Frm滑台();
            frm.ShowDialog();
        }

        private void pl金属浴_Click(object sender, EventArgs e)
        {
            Frm金属浴 frm = new Frm金属浴();
            frm.ShowDialog();
        }

        private void pl系统设置_Click(object sender, EventArgs e)
        {
            Frm系统设置 frm = new Frm系统设置();
            frm.ShowDialog();
        }

        private void pl三工位移液模组_Click(object sender, EventArgs e)
        {
            Frm三工位移液模组 frm = new Frm三工位移液模组();
            frm.ShowDialog();
        }

        private void pl单工位移液模组_Click(object sender, EventArgs e)
        {
            Frm单工位加液 frm = new Frm单工位加液("");
            frm.ShowDialog();
        }

        private void pl固体加样仪_Click(object sender, EventArgs e)
        {
            Frm固体加样仪 frm = new Frm固体加样仪();
            frm.ShowDialog();
        }

        private void pl粉桶架_Click(object sender, EventArgs e)
        {
            List<(int row, int col, string groupName)> 样品瓶左侧可以使用点位 = 样品瓶点位控制类.FindAllBy状态(样粉瓶点位控制类.点位组.左组, 样粉瓶点位控制类.点位状态.未处理);
            List<(int row, int col, string groupName)> 样品瓶右侧可以使用点位 = 样品瓶点位控制类.FindAllBy状态(样粉瓶点位控制类.点位组.右组, 样粉瓶点位控制类.点位状态.未处理);
            Frm样粉瓶 frm = new Frm样粉瓶(样品瓶左侧可以使用点位, 样品瓶右侧可以使用点位);
            frm.ShowDialog();
        }

        private void pl液路选择_Click(object sender, EventArgs e)
        {
            Frm液路选择 frm = new Frm液路选择();
            frm.ShowDialog();
        }

        /// <summary>
        /// 串口发送接收
        /// </summary>
        /// <param name="data"></param>
        /// <returns></returns>
        public static byte[] COM2Comand(string data)
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            byte temp = 0;
            int recLen = 0;

            try
            {
                //清空接收缓存
                Frm主界面.serialPort2.DiscardOutBuffer();

                Frm主界面.serialPort2.Write(data);
            }
            catch (Exception) { }
            byte[] rec = new byte[64];

            int cnt = 0;
            Frm主界面.serialPort2.ReadTimeout = 500;

            while (true)
            {
                try
                {
                    //接收第一个字节
                    if (cnt == 0)
                    {
                        temp = (byte)Frm主界面.serialPort2.ReadByte();
                        if (cnt < 64) { rec[cnt++] = temp; }
                        Frm主界面.serialPort2.ReadTimeout = 10;
                    }
                    else
                    {
                        temp = (byte)Frm主界面.serialPort2.ReadByte();
                        if (cnt < 64) { rec[cnt++] = temp; }
                    }
                }
                catch (TimeoutException)
                {
                    if (cnt <= 2) { return null; }

                    byte[] buff = new byte[cnt];
                    Array.Copy(rec, buff, cnt);

                    recLen = buff.Length;
                    byte[] crc = new byte[2];
                    crc = Modbus.ModBusCRC(buff, 0, recLen - 2);
                    if (crc[0] == buff[recLen - 2] && crc[1] == buff[recLen - 1])
                    {
                        return buff;
                    }
                    else
                    {
                        return null;
                    }
                }
                catch (Exception)
                {
                    return null;
                }
            }
        }

        /// <summary>
        /// 串口发送接收
        /// </summary>
        /// <param name="data"></param>
        /// <returns></returns>
        public static byte[] COM1Comand(byte[] data)
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            // 261126-codex修改：统一串行化滑台/天平Modbus事务，防止不同设备的响应互相串线。
            lock (COM1事务锁)
            {
                byte temp = 0;
                int recLen = 0;

                try
                {
                    // 261126-codex修改：新事务前同时清理输入和输出残留数据。
                    Frm主界面.serialPort1.DiscardInBuffer();
                    Frm主界面.serialPort1.DiscardOutBuffer();

                    Frm主界面.serialPort1.Write(data, 0, data.Length);
                }
                catch (Exception ex)
                {
                    系统运行日志.异常("串口1", "发送失败", ex);
                    return null;
                }
                byte[] rec = new byte[64];

                int cnt = 0;
                Frm主界面.serialPort1.ReadTimeout = 1000;

                while (true)
                {
                    try
                    {
                        //接收第一个字节
                        if (cnt == 0)
                        {
                            temp = (byte)Frm主界面.serialPort1.ReadByte();
                            if (cnt < 64) { rec[cnt++] = temp; }
                            Frm主界面.serialPort1.ReadTimeout = 100;
                        }
                        else
                        {
                            temp = (byte)Frm主界面.serialPort1.ReadByte();
                            if (cnt < 64) { rec[cnt++] = temp; }
                        }
                    }
                    catch (TimeoutException)
                    {
                        if (cnt <= 2) { return null; }

                        byte[] buff = new byte[cnt];
                        Array.Copy(rec, buff, cnt);
                        recLen = buff.Length;
                        byte[] crc = Modbus.ModBusCRC(buff, 0, recLen - 2);
                        if (crc[0] == buff[recLen - 2] && crc[1] == buff[recLen - 1])
                        {
                            return buff;
                        }
                        return null;
                    }
                    catch (Exception ex)
                    {
                        系统运行日志.异常("串口1", "接收失败", ex);
                        return null;
                    }
                }
            }
        }


        /// <summary>
        /// 串口发送接收
        /// </summary>
        /// <param name="data"></param>
        /// <returns></returns>
        public static byte[] COM3Comand(byte[] data)
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            byte temp = 0;
            int recLen = 0;

            try
            {
                //清空接收缓存
                Frm主界面.serialPort3.DiscardOutBuffer();

                Frm主界面.serialPort3.Write(data, 0, data.Length);
            }
            catch (Exception) { }
            byte[] rec = new byte[64];

            int cnt = 0;
            Frm主界面.serialPort3.ReadTimeout = 500;

            while (true)
            {
                try
                {
                    //接收第一个字节
                    if (cnt == 0)
                    {
                        temp = (byte)Frm主界面.serialPort3.ReadByte();
                        if (cnt < 64) { rec[cnt++] = temp; }
                        Frm主界面.serialPort3.ReadTimeout = 100;
                    }
                    else
                    {
                        temp = (byte)Frm主界面.serialPort3.ReadByte();
                        if (cnt < 64) { rec[cnt++] = temp; }
                    }
                }
                catch (TimeoutException)
                {
                    if (cnt <= 2) { return null; }

                    byte[] buff = new byte[cnt];
                    Array.Copy(rec, buff, cnt);

                    recLen = buff.Length;
                    byte[] crc = new byte[2];
                    crc = Modbus.ModBusCRC(buff, 0, recLen - 2);
                    if (crc[0] == buff[recLen - 2] && crc[1] == buff[recLen - 1])
                    {
                        return buff;
                    }
                    else
                    {
                        return null;
                    }
                }
                catch (Exception)
                {
                    return null;
                }
            }
        }

        private void bt_开始_Click(object sender, EventArgs e)
        {
            try
            {
                批量处理队列 批量处理队列 = new 批量处理队列(this);
                批量处理队列.ShowDialog();
                //ps_称重舱门打开_method();
            }
            catch (Exception) { }
        }
        private void Ps_复位_method()
        {
            Priorityqueue.添加_Task(async()=> {await AgentStartupResetAsync();AgentWorkflowBridge.LocalStartupResetCompleted();}, priority: 0);
        }
        public async Task AgentStartupResetAsync()
        {
            CVRemote.OperatorControl.ThrowIfStopped();
            // 261126-codex修改：复位时先将机械臂运行到初始安全点并完成三层确认，之后才允许滑台回原点。
            bool 机械臂复位状态 = await 机械臂运行到初始安全点Async();
            if (!机械臂复位状态) throw new InvalidOperationException("机械臂初始安全点复位失败");
            //滑台复位
            bool 滑台完成状态 = await 滑台.回原点();
            // 261126-codex修改：滑台回零失败后立即终止本次复位任务，禁止暂停状态下继续驱动其他机构。
            if (!滑台完成状态) throw new InvalidOperationException("滑台回原点失败");
            //固体加样仪复位
            bool 固体加样完成状态 = await 固体加样仪.舱门复位();
            // 261126-codex修改：舱门连续重试仍未到位时必须显式暂停、弹窗和触发异常邮件，禁止静默继续。
            if (!固体加样完成状态)
            {
                Console.WriteLine("自动---------------固体加样仪舱门复位失败!");
                自动化CV测试平台.HumanUi.LocalNotice("固体加样仪舱门复位失败，流程已暂停！");
                Priorityqueue.暂停("固体加样仪舱门复位失败！");
                throw new InvalidOperationException("固体加样仪舱门复位失败");
            }
            //单工位复位
            bool 单工位完成状态 = await _1_3工位加液.复位("1");
            if (!单工位完成状态) throw new InvalidOperationException("单工位复位失败");

            //多工位清洗
            string 文件路径 = Path.Combine(Application.StartupPath, "多工位加液配置数据.json");

            if (!File.Exists(文件路径)) throw new FileNotFoundException("缺少多工位加液配置数据.json");
            string json = File.ReadAllText(文件路径);
            var serializer = new JavaScriptSerializer();
            List<Dictionary<string, object>> 配置列表 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

            if (配置列表 == null || 配置列表.Count == 0) throw new InvalidDataException("多工位加液配置为空");

            foreach (int 工位 in 当前使用工位)
            {
                if (!await _1_3工位加液.多复位(工位.ToString())) throw new InvalidOperationException($"工位{工位}复位失败");
            }
       
            foreach (var data in 配置列表)
            {
                // 解析是否移动
                bool 是否移动 = false;
                bool.TryParse(data["是否移动"]?.ToString(), out 是否移动);

                if (是否移动)
                {
                    if (!await _1_3工位加液.舵机升降(0)) throw new InvalidOperationException("升降失败");
                    int 角度 = int.TryParse(data["舵机角度"]?.ToString(), out int a) ? a : 0;
                    if (!await _1_3工位加液.多舵机旋转("3", 角度)) throw new InvalidOperationException("舵机旋转失败");
                    await Task.Delay(1000);
                    if (!await _1_3工位加液.多舵机旋转("3", 角度)) throw new InvalidOperationException("舵机旋转失败");
                    await Task.Delay(1000);

                    int 升降值 = int.TryParse(data["电机升降"]?.ToString(), out int b) ? b : 0;
                    if (!await _1_3工位加液.舵机升降(升降值)) throw new InvalidOperationException("升降失败");
                }

                foreach (int 工位 in 当前使用工位)
                {
                    bool 状态 = await _1_3工位加液.多液量设置(工位.ToString(), data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                    if (!状态) throw new InvalidOperationException($"工位{工位} 加液状态失败");
                }
            }
            //多工位复位
            bool 升降状态 = await _1_3工位加液.舵机升降(-64000, 300, 1000, 250, 50);
            if (!升降状态) throw new InvalidOperationException("电机复位未到位");
            bool 复位状态 = await _1_3工位加液.置于0点();
            if (!复位状态) throw new InvalidOperationException("电机复位未成功");
            if (!await _1_3工位加液.多舵机旋转("3", 1100)) throw new InvalidOperationException("舵机复位失败");
            await Task.Delay(1000);
            if (!await _1_3工位加液.多舵机旋转("3", 1100)) throw new InvalidOperationException("舵机复位失败");


        }
        public string[] ParsePosition(string input)
        {
            // 去掉 "-"
            input = input.Replace("-", "");

            // 如果长度不足 3，返回空数组或抛出异常
            if (input.Length < 3)
            {
                throw new ArgumentException("输入格式不正确，长度不足3位：" + input);
            }

            // 拆成 3 部分
            string part1 = input.Substring(0, 1);
            string part2 = input.Substring(1, 1);
            string part3 = input.Substring(2);

            return new string[] { part1, part2, part3 };
        }

        private bool 是否运动金属域 = false;
        public async void ps_称重舱门打开_method()
        {
            if (AgentWorkflowBridge.Active || AgentWorkflowBridge.Abandoned)
            { 自动化CV测试平台.HumanUi.LocalNotice("Agent流程运行中或已停止待复核，禁止重复启动"); return; }
            try { await AgentBuildWorkflowAsync(); }
            catch (Exception ex) { Priorityqueue.暂停("完整流程失败：" + ex.Message); }
        }

        public async Task AgentBuildWorkflowAsync()
        {
            // ==================================================
            // 一次完整批处理只生成一次批次号
            // 例如12个样品内部跑4轮，4轮共用这个批次号
            // ==================================================
            当前批处理批次号 =
                DateTime.Now.ToString("yyyyMMdd_HHmmss");
            // 261126-codex修改：同一批实验共用一个系统运行日志txt文件。
            系统运行日志.开始批次(当前批处理批次号);

            // 新批处理从第0批重新开始，
            // 等真正组成第一组三通道时再 +1
            当前三通道批次序号 = 0;
            当前使用工位 = new List<int> { 2, 3, 4 };
            是否运动金属域 = false;
            是否需要复位 = false;

            Console.WriteLine(
                $"开始新的批处理，批次号：{当前批处理批次号}");
            Console.WriteLine(
                $"批处理包含 {dictionary.Count} 个样品");
            await Task.Delay(1000);

            try
            {
                int 金属浴放入计数 = 0;
                foreach (var kvp in dictionary)
                {
                    if (金属浴放入计数 == 0)
                    {
                        初始运动();
                    }

                    string key = kvp.Key;
                    Dictionary<string, string> values = kvp.Value;

                    string[] 样品瓶 = ParsePosition(key);

                    //固体加样仪舱门打开
                    Priorityqueue.添加_Task(async () =>
                    {
                        bool 完成状态 = await 固体加样仪.舱门最大();
                        if (!完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("舱门最大运行失败"); Priorityqueue.暂停("固体加样仪最大失败！"); return; }
                    }, priority: 0);

                    机械臂抓($"{样品瓶[0]}第{样品瓶[1]}排样品瓶", $"取{样品瓶[0]}第{样品瓶[1]}排样品瓶", int.Parse(样品瓶[2]) - 1);
                    switch (样品瓶[0].ToString())
                    {
                        case "左":
                            样品瓶点位控制类.Set(样粉瓶点位控制类.点位组.左组, int.Parse(样品瓶[1]) - 1, int.Parse(样品瓶[2]) - 1, 样粉瓶点位控制类.点位状态.处理中);
                            break;
                        case "右":
                            样品瓶点位控制类.Set(样粉瓶点位控制类.点位组.右组, int.Parse(样品瓶[1]) - 1, int.Parse(样品瓶[2]) - 1, 样粉瓶点位控制类.点位状态.处理中);
                            break;
                    }
                    机械臂放("样品瓶", "取样品瓶", 0);

                    Priorityqueue.添加_Task(async () =>
                    {
                        bool 固体加样仪复位状态 = await 固体加样仪.舱门复位();
                        if (!固体加样仪复位状态) { 自动化CV测试平台.HumanUi.LocalNotice("固体加样仪复位失败!"); Priorityqueue.暂停("固体加样仪复位失败!"); return; }
                        await Task.Delay(1000);

                    }, priority: 0);

                    foreach (var val in values)
                    {
                        string 粉桶架编号 = val.Key;
                        string 固体加样仪参数 = val.Value;

                        string[] parts = 固体加样仪参数.Split(',');

                        string 质量 = parts[0].Split(':')[1].Trim();
                        string 精度 = parts[1].Split(':')[1].Trim();

                        string[] 粉桶架 = ParsePosition(粉桶架编号);

                        Priorityqueue.添加_Task(async () =>
                        {
                            bool 对齐状态 = await 固体加样仪.粉筒对齐();
                            if (!对齐状态) { 自动化CV测试平台.HumanUi.LocalNotice("粉桶对齐失败!"); Priorityqueue.暂停("固体加样仪对齐失败！"); return; }
                        }, priority: 0);
                        机械臂抓($"{粉桶架[0]}第{粉桶架[1]}排粉桶架", $"取{粉桶架[0]}第{粉桶架[1]}排粉桶架", int.Parse(粉桶架[2]) - 1, 50);

                        // 视觉检查点 A 接入位置：
                        // 检查函数仅在识别结果为 EMPTY 时返回 true；人工恢复后会自动重新拍照。
                        // 261126-codex修改：首次失败邮件通知并暂停；二次失败需人工再次确认安全后继续。
                        Priorityqueue.添加视觉人工复检检查点(
                            "粉筒放置前天平空位检查",
                            () => 执行视觉检查Async("EMPTY", "检查点A_放置前"),
                            "天平不是空位，或相机/模型检查失败。请人工处理后点击“确认并复检”",
                            null); // 261126-codex修改：邮件由统一的异常暂停入口发送，避免重复通知。
                        机械臂放("粉桶架", "取粉桶架", 0);

                        // 视觉检查点 B 接入位置：
                        // 检查函数仅在识别结果为 NORMAL 时返回 true；通过后才会执行舱门复位。
                        // 261126-codex修改：首次失败邮件通知并暂停；二次失败需人工再次确认安全后继续。
                        Priorityqueue.添加视觉人工复检检查点(
                            "粉筒放置状态检查",
                            () => 执行视觉检查Async("NORMAL", "检查点B_放置后"),
                            "粉筒未正常放置，或相机/模型检查失败。请人工处理后点击“确认并复检”",
                            null); // 261126-codex修改：邮件由统一的异常暂停入口发送，避免重复通知。
                        Priorityqueue.添加_Task(async () =>
                        {
                            bool 舱门复位状态 = await 固体加样仪.舱门复位();
                            if (!舱门复位状态) { 自动化CV测试平台.HumanUi.LocalNotice("舱门复位失败!"); Priorityqueue.暂停("固体加样仪复位失败！"); return; }
                        }, priority: 0);
                        Priorityqueue.添加_Task(async () =>
                        {
                            string te_质量 = 质量;
                            string te_质量标准 = 精度;

                            decimal dspeed = 0;
                            if (decimal.TryParse(te_质量, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("质量错误"); return; }
                            int speed = (int)(dspeed * 10);

                            int 质量标准 = 0;
                            if (te_质量标准 == null || te_质量标准 == "") { 自动化CV测试平台.HumanUi.LocalNotice("请先选择质量标准！"); return; }
                            switch (te_质量标准)
                            {
                                case "标准":
                                    质量标准 = 2;
                                    break;
                                case "精细":
                                    质量标准 = 1;
                                    break;
                            }

                            var (固体加样仪出料状态, 当前质量) = await 固体加样仪.出料(speed, 质量标准);

                            var 数据记录 = new Dictionary<string, double>()
                            {
                                { 粉桶架编号, 当前质量 }
                            };
                            if (!固体加样仪参数记录.ContainsKey(key))
                            {
                                固体加样仪参数记录[key] = new List<Dictionary<string, double>>();
                            }

                            固体加样仪参数记录[key].Add(数据记录);

                        }, priority: 0);
                        
                        Priorityqueue.添加_Task(async () =>
                        {
                            bool 加样任务状态 = await 固体加样仪.查询加样任务状态(1);
                            if (!加样任务状态) { 自动化CV测试平台.HumanUi.LocalNotice("对齐状态失败"); Priorityqueue.暂停("固体加样仪对齐失败！"); return; }
                        }, priority: 0);

                        Priorityqueue.添加_Task(async () =>
                        {
                            bool 对齐状态 = await 固体加样仪.粉筒对齐();
                            if (!对齐状态) { 自动化CV测试平台.HumanUi.LocalNotice("对齐状态失败"); Priorityqueue.暂停("固体加样仪对齐失败！"); return; }
                        }, priority: 0);
                        await Task.Delay(15000);
                        机械臂抓("粉桶架", "取粉桶架", 0);
                        机械臂放($"放{粉桶架[0]}第{粉桶架[1]}排粉桶架", $"放取{粉桶架[0]}第{粉桶架[1]}排粉桶架", int.Parse(粉桶架[2]) - 1);
                    }

                    Priorityqueue.添加_Task(async () =>
                    {
                        bool 舱门状态 = await 固体加样仪.舱门最大();
                        Console.WriteLine("舱门最大");
                        if (!舱门状态) { 自动化CV测试平台.HumanUi.LocalNotice("舱门最大运动失败!"); Priorityqueue.暂停("固体加样仪最大失败！"); return; }
                        await _1_3工位加液.单舵机旋转("3", 0);
                        await _1_3工位加液.单舵机旋转("3", 0);

                    }, priority: 0);

                    机械臂抓("样品瓶", "取样品瓶", 0);
                    机械臂放("单工位", "取单工位", 0);

                    单工位运行(key);
                    Priorityqueue.添加_Task(async () =>
                    {
                        await _1_3工位加液.单舵机旋转("3", 0);

                    }, priority: 0);
                    机械臂抓("单工位", "取单工位", 0);

                    var 孔位为假 = 金属域孔位控制类.FindFirstFalse();
                    if (孔位为假 == null) { 自动化CV测试平台.HumanUi.LocalNotice("金属域的孔位已全部占用！请手动处理"); return; }
                    机械臂放($"第{孔位为假.Value.row + 1}排金属浴", $"取第{孔位为假.Value.row + 1}排金属浴", 孔位为假.Value.col);
                    金属域孔位控制类.Set(孔位为假.Value.row, 孔位为假.Value.col, true, key);
                    金属浴放入计数++;
                    if (金属浴放入计数 == 3)
                    {
                        金属浴放入计数 = 0;
                        后续运动();
                    }
                }
                if (金属浴放入计数 > 0)
                {
                    后续运动();
                }
            }
            catch (Exception) { Priorityqueue.暂停("完整流程入队失败"); throw; }
        }
        private List<int> 当前使用工位 = new List<int> { 2, 3, 4 };

        private bool 是否需要复位 = false;
        private void 后续运动()
        {
            int 孔位为真的个数 = 金属域孔位控制类.CountTrue();
            if (孔位为真的个数 == 0) { 自动化CV测试平台.HumanUi.LocalNotice("未放任何样品瓶"); return; }
            int 三工位放入样瓶 = 0;
            for (int i = 0; i < 孔位为真的个数; i++)
            {
                Console.WriteLine($"金属域是否运动{是否运动金属域}");
                if (!是否运动金属域)
                {
                    Priorityqueue.添加_Task(async () =>
                    {
                        await 金属域控制类.设置温度(int.Parse(金属域.目标温度) * 100);
                        await Task.Delay(1000);
                        await 金属域控制类.设置转速(int.Parse(金属域.目标转数));
                        await Task.Delay(int.Parse(金属域.目标延时) * 1000);
                        await 金属域控制类.设置转速(0);
                        await 金属域控制类.设置温度(0);
                    }, priority: 0);
                    是否运动金属域 = true;
                }

                var 孔位为真 = 金属域孔位控制类.FindFirstTrue();
                if (孔位为真 == null) { 自动化CV测试平台.HumanUi.LocalNotice("金属域的孔位全部被占用！请手动处理"); return; }
                机械臂抓($"第{孔位为真.Value.row + 1}排金属浴", $"取第{孔位为真.Value.row + 1}排金属浴", 孔位为真.Value.col);
                string 样粉瓶编号 = 金属域孔位控制类.GetDescription(孔位为真.Value.row, 孔位为真.Value.col);
                金属域孔位控制类.Set(孔位为真.Value.row, 孔位为真.Value.col, false);

                //多工位复位
                Priorityqueue.添加_Task(async () =>
                {
                    bool 升降状态 = await _1_3工位加液.舵机升降(-64000, 300, 1000, 250, 50);
                    if (!升降状态) { 自动化CV测试平台.HumanUi.LocalNotice("电机复位正常未到位"); return; }
                    bool 复位状态 = await _1_3工位加液.置于0点();
                    if (!复位状态) { 自动化CV测试平台.HumanUi.LocalNotice("电机复位未成功"); return; }
                    await _1_3工位加液.多舵机旋转("3", 1100);
                    await Task.Delay(1000);
                    await _1_3工位加液.多舵机旋转("3", 1100);

                }, priority: 0);
                int 几号工位 = i + 1;
                机械臂放($"{几号工位}工位", $"取{几号工位}工位", 0);
                当前使用工位.Add(几号工位 + 1);
                三工位放入样瓶++;

                Priorityqueue.添加_Task(async () =>
                {
                    Console.WriteLine($"当前几号工位{几号工位}");
                    switch (几号工位)
                    {
                        case 1:
                            三工位一号样粉瓶编号 = 样粉瓶编号;
                            Console.WriteLine($"三工位1号样粉瓶编号{三工位一号样粉瓶编号}");
                            break;
                        case 2:
                            三工位二号样粉瓶编号 = 样粉瓶编号;
                            Console.WriteLine($"三工位2号样粉瓶编号{三工位二号样粉瓶编号}");
                            break;
                        case 3:
                            三工位三号样粉瓶编号 = 样粉瓶编号;
                            Console.WriteLine($"三工位3号样粉瓶编号{三工位三号样粉瓶编号}");
                            break;
                    }
                    await Task.Delay(100);
                }, priority: 0);

                if (三工位放入样瓶 == 3 || i == 孔位为真的个数 - 1)
                {

                    // 当前组的任务进入队列后立即重新计数，避免下一组继续累加。
                    int 本组样品数量 = 三工位放入样瓶;
                    三工位放入样瓶 = 0;

                    Priorityqueue.添加_Task(async () =>
                    {
                        当前三通道批次序号++;

                        // 把当前批次序号保存到局部变量。
                        // 后面的参比和样品测试都使用这个值。
                        int 本组三通道批次序号 =
                            当前三通道批次序号;

                        Console.WriteLine(
                            $"========== 第{本组三通道批次序号}批三通道测试开始 ==========");

                        当前使用工位 = 当前使用工位.Take(本组样品数量).ToList();

                        // 保存本组样品快照。后续参比和样品测试只使用该快照，
                        // 然后清空临时工位编号，防止最后不足3个样品时沿用上一组编号。
                        string[] 本组三通道样品 =
                        {
                            三工位一号样粉瓶编号,
                            三工位二号样粉瓶编号,
                            三工位三号样粉瓶编号
                        };
                        三工位一号样粉瓶编号 = null;
                        三工位二号样粉瓶编号 = null;
                        三工位三号样粉瓶编号 = null;

                        string 文件路径 = Path.Combine(Application.StartupPath, "多工位加液配置数据.json");

                        if (!File.Exists(文件路径))
                            return;


                        try
                        {
                            string json = File.ReadAllText(文件路径);
                            var serializer = new JavaScriptSerializer();
                            List<Dictionary<string, object>> 配置列表 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                            if (配置列表 == null || 配置列表.Count == 0)
                                return;

                            foreach (int 工位 in 当前使用工位)
                            {
                                await _1_3工位加液.多复位(工位.ToString());
                            }
                            //await _1_3工位加液.多复位("2");
                            //await _1_3工位加液.多复位("3");
                            //await _1_3工位加液.多复位("4");

                            foreach (var data in 配置列表)
                            {
                                // 解析是否移动
                                bool 是否移动 = false;
                                bool.TryParse(data["是否移动"]?.ToString(), out 是否移动);

                                if (是否移动)
                                {
                                    await _1_3工位加液.舵机升降(0);
                                    int 角度 = int.TryParse(data["舵机角度"]?.ToString(), out int a) ? a : 0;
                                    await _1_3工位加液.多舵机旋转("3", 角度);
                                    await Task.Delay(1000);
                                    await _1_3工位加液.多舵机旋转("3", 角度);
                                    await Task.Delay(1000);

                                    int 升降值 = int.TryParse(data["电机升降"]?.ToString(), out int b) ? b : 0;
                                    await _1_3工位加液.舵机升降(升降值);
                                }

                                foreach (int 工位 in 当前使用工位)
                                {
                                    bool 状态 = await _1_3工位加液.多液量设置(工位.ToString(), data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                    if (!状态)
                                    {
                                        自动化CV测试平台.HumanUi.LocalNotice($"工位{工位} 加液状态失败！");
                                        return;
                                    }
                                }
                                //bool 一号清理加液状态 = await _1_3工位加液.多液量设置("2", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!一号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                                //bool 二号清理加液状态 = await _1_3工位加液.多液量设置("3", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!二号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                                //bool 三号清理加液状态 = await _1_3工位加液.多液量设置("4", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!三号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                            }

                            int 吸液区旋转角度 = int.Parse(Setting.ReadItem("吸液区旋转"));
                            int 吸液区升降脉冲 = int.Parse(Setting.ReadItem("吸液区升降"));
                            int 废液区旋转角度 = int.Parse(Setting.ReadItem("废液区旋转"));
                            int 废液区升降脉冲 = int.Parse(Setting.ReadItem("废液区升降"));
                            //// 加液后流程
                            //await _1_3工位加液.舵机升降(0);
                            //await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            //await Task.Delay(1000);
                            //await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            //await _1_3工位加液.舵机升降(吸液区升降脉冲);
                            //foreach (int 工位 in 当前使用工位)
                            //{
                            //    await _1_3工位加液.抽液(工位.ToString(), "4", "1");
                            //}


                            //await _1_3工位加液.舵机升降(0);
                            //await _1_3工位加液.多舵机旋转("3", 废液区旋转角度);
                            //await Task.Delay(1000);
                            //await _1_3工位加液.多舵机旋转("3", 废液区旋转角度);
                            //await _1_3工位加液.舵机升降(废液区升降脉冲);

                            //foreach (int 工位 in 当前使用工位)
                            //{
                            //    await _1_3工位加液.排液(工位.ToString(), "1");
                            //}

                            // 20260123xwz改进加液流程(start)
                            foreach (int 工位 in 当前使用工位)
                            {
                                bool 一号清理加液状态 = await _1_3工位加液.多液量设置(工位.ToString(), "3", "2", "6");
                                if (!一号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("清洗液添加失败"); return; }
                                //await 酸洗分析仪执行("参比前清洗");
                                await _1_3工位加液.多液量设置(工位.ToString(), "5", "2", "6");
                                await _1_3工位加液.多液量设置(工位.ToString(), "5", "2", "6");
                                await _1_3工位加液.多液量设置(工位.ToString(), "4", "2", "6");
                                await _1_3工位加液.多液量设置(工位.ToString(), "2", "2", "6");
                            }
                            //20260123xwz改进加液流程(end)

                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await _1_3工位加液.舵机升降(吸液区升降脉冲);
                            string 一号 = Setting.ReadItem("一号抽液泵");
                            string 二号 = Setting.ReadItem("二号抽液泵");
                            string 三号 = Setting.ReadItem("三号抽液泵");

                            string[] 液量设置 = new string[] { 一号, 二号, 三号 };
                            foreach (int 工位 in 当前使用工位)
                            {
                                int 液量键 = 工位 - 2;
                                string 液量 = 液量设置[液量键];
                                await _1_3工位加液.多液量设置(工位.ToString(), "4", "3", "6");
                            }



                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 1100);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 1100);
                            Console.WriteLine("参比运行完成");
                            await Task.Delay(180000);
                            while (!await 三通道固定参数分析仪执行(
                                "参比",
                                "参比分析仪参数.json",
                                "参比分析仪参数",
                                本组三通道批次序号,
                                本组三通道样品))
                            {
                                await Priorityqueue.暂停并等待恢复Async(
                                    "参比CV参数或三通道样品配置不完整。处理后点击“确认并复检”");
                            }

                        }

                        catch (Exception ex)
                        {
                            if (AgentWorkflowBridge.RemoteMode) { Priorityqueue.暂停("参比流程失败：" + ex.Message); throw; }
                            自动化CV测试平台.HumanUi.LocalNotice("执行多工位参比流程出错：" + ex.Message);
                        }



                        try
                        {
                            string json = File.ReadAllText(文件路径);
                            var serializer = new JavaScriptSerializer();
                            List<Dictionary<string, object>> 配置列表 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                            if (配置列表 == null || 配置列表.Count == 0)
                                return;

                            foreach (int 工位 in 当前使用工位)
                            {
                                await _1_3工位加液.多复位(工位.ToString());
                            }
                            //await _1_3工位加液.多复位("2");
                            //await _1_3工位加液.多复位("3");
                            //await _1_3工位加液.多复位("4");

                            foreach (var data in 配置列表)
                            {
                                // 解析是否移动
                                bool 是否移动 = false;
                                bool.TryParse(data["是否移动"]?.ToString(), out 是否移动);

                                if (是否移动)
                                {
                                    await _1_3工位加液.舵机升降(0);
                                    int 角度 = int.TryParse(data["舵机角度"]?.ToString(), out int a) ? a : 0;
                                    await _1_3工位加液.多舵机旋转("3", 角度);
                                    await Task.Delay(1000);
                                    await _1_3工位加液.多舵机旋转("3", 角度);
                                    await Task.Delay(1000);

                                    int 升降值 = int.TryParse(data["电机升降"]?.ToString(), out int b) ? b : 0;
                                    await _1_3工位加液.舵机升降(升降值);
                                }

                                foreach (int 工位 in 当前使用工位)
                                {
                                    bool 状态 = await _1_3工位加液.多液量设置(工位.ToString(), data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                    if (!状态)
                                    {
                                        自动化CV测试平台.HumanUi.LocalNotice($"工位{工位} 加液状态失败！");
                                        return;
                                    }
                                }
                                //bool 一号清理加液状态 = await _1_3工位加液.多液量设置("2", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!一号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                                //bool 二号清理加液状态 = await _1_3工位加液.多液量设置("3", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!二号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                                //bool 三号清理加液状态 = await _1_3工位加液.多液量设置("4", data["抽孔位"]?.ToString(), data["液量"]?.ToString(), data["排孔位"]?.ToString());
                                //if (!三号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                            }

                            int 吸液区旋转角度 = int.Parse(Setting.ReadItem("吸液区旋转"));
                            int 吸液区升降脉冲 = int.Parse(Setting.ReadItem("吸液区升降"));
                            int 废液区旋转角度 = int.Parse(Setting.ReadItem("废液区旋转"));
                            int 废液区升降脉冲 = int.Parse(Setting.ReadItem("废液区升降"));

                            // 20260123xwz改进加液流程(start)
                            foreach (int 工位 in 当前使用工位)
                            {
                                bool 一号清理加液状态 = await _1_3工位加液.多液量设置(工位.ToString(), "3", "2", "6");
                                if (!一号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("清洗液添加失败"); return; }
                                //await 酸洗分析仪执行("样品前清洗");
                                await _1_3工位加液.多液量设置(工位.ToString(), "5", "2", "6");
                                await _1_3工位加液.多液量设置(工位.ToString(), "5", "2", "6");
                                await _1_3工位加液.多液量设置(工位.ToString(), "2", "2", "6");
                            }
                            //20260123xwz改进加液流程(end)

                            // 加液后流程
                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await _1_3工位加液.舵机升降(吸液区升降脉冲);
                            foreach (int 工位 in 当前使用工位)
                            {
                                await _1_3工位加液.抽液(工位.ToString(), "1", "0");
                                //xwz changed "1","1" to "1","0" ---原来是1排1ml，现在不排液体
                            }
                            //await _1_3工位加液.抽液("2", "1", "0.5");
                            //await _1_3工位加液.抽液("3", "1", "0.5");
                            //await _1_3工位加液.抽液("4", "1", "0.5");

                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 废液区旋转角度);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 废液区旋转角度);
                            await _1_3工位加液.舵机升降(废液区升降脉冲);

                            foreach (int 工位 in 当前使用工位)
                            {
                                await _1_3工位加液.排液(工位.ToString(), "1");
                            }
                            //await _1_3工位加液.排液("2", "1");
                            //await _1_3工位加液.排液("3", "1");
                            //await _1_3工位加液.排液("4", "1");

                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 吸液区旋转角度);
                            await _1_3工位加液.舵机升降(吸液区升降脉冲);
                            string 一号 = Setting.ReadItem("一号抽液泵");
                            string 二号 = Setting.ReadItem("二号抽液泵");
                            string 三号 = Setting.ReadItem("三号抽液泵");

                            string[] 液量设置 = new string[] { 一号, 二号, 三号 };
                            foreach (int 工位 in 当前使用工位)
                            {
                                int 液量键 = 工位 - 2;
                                string 液量 = 液量设置[液量键];
                                await _1_3工位加液.多液量设置(工位.ToString(), "1", "4", "6");
                                //xwz changed 中间的“液量”改为固定4ml
                            }
                            //for (int r = 0; r < 当前使用工位.Count; r++)
                            //{
                            //    int 工位 = 当前使用工位[r];
                            //    string 液量 = 液量设置[r];
                            //    await _1_3工位加液.多液量设置(工位.ToString(), "1", 液量, "6");
                            //}
                            //await _1_3工位加液.多液量设置("2", "1", $"{一号}", "6");
                            //await _1_3工位加液.多液量设置("3", "1", $"{二号}", "6");
                            //await _1_3工位加液.多液量设置("4", "1", $"{三号}", "6");

                            await _1_3工位加液.舵机升降(0);
                            await _1_3工位加液.多舵机旋转("3", 1100);
                            await Task.Delay(1000);
                            await _1_3工位加液.多舵机旋转("3", 1100);
                            Console.WriteLine("多工位运行完成");
                            await Task.Delay(180000);
                            while (!await 三通道分析仪执行(
                                null,
                                本组三通道批次序号,
                                本组三通道样品))
                            {
                                await Priorityqueue.暂停并等待恢复Async(
                                    "有效样品缺少CV参数。请补全参数后点击“确认并复检”");
                            }

                            foreach (var data in 配置列表)
                            {
                                int 升降值 = int.TryParse(data["电机升降"]?.ToString(), out int b) ? b : 0;
                                await _1_3工位加液.舵机升降(升降值);

                               continue;

                            }
                            await 清洗模块控制.打开清洗模块();

                            await Task.Delay(1000);

                            for (int l = 0; l < 3; l++)
                            {

                                await _1_3工位加液.多液量设置((l + 2).ToString(), "1", "5", "1");
                            }

                            for(int w = 0; w < 3;w++)
                            {
                                await Task.Delay(5000);
                                await 清洗模块控制.关闭清洗模块();
                                for (int l = 0; l < 3; l++)
                                {

                                    await _1_3工位加液.多液量设置((l + 2).ToString(), "2", "5", "1");
                                }

                                for (int l = 0; l < 3; l++)
                                {

                                    await _1_3工位加液.多液量设置((l + 2).ToString(), "1", "5", "1");
                                }

                                await 清洗模块控制.打开清洗模块();
                                await Task.Delay(20000);
                            }

                            await _1_3工位加液.舵机升降(0);

                        }

                        catch (Exception ex)
                        {
                            if (AgentWorkflowBridge.RemoteMode) { Priorityqueue.暂停(ex.Message); throw; }
                            自动化CV测试平台.HumanUi.LocalNotice("执行多工位流程出错：" + ex.Message);
                        }
                    }, priority: 0);

                    是否运动金属域 = false;

                    for (int r = 0; r < 孔位为真的个数; r++)
                    {
                        机械臂抓($"{r + 1}工位", $"取{r + 1}工位", 0);
                        var 处理中的点位 = 样品瓶点位控制类.FindFirstBy状态(样粉瓶点位控制类.点位状态.处理中);
                        if (处理中的点位 == null) { 自动化CV测试平台.HumanUi.LocalNotice("样品瓶没空位"); return; }
                        Console.WriteLine($"处理列数{处理中的点位.Value.col}");

                        机械臂放($"{处理中的点位.Value.groupName}第{处理中的点位.Value.row + 1}排样品瓶", $"取{处理中的点位.Value.groupName}第{处理中的点位.Value.row + 1}排样品瓶", 处理中的点位.Value.col);
                        switch (处理中的点位.Value.groupName.ToString())
                        {
                            case "左":
                                样品瓶点位控制类.Set(样粉瓶点位控制类.点位组.左组, 处理中的点位.Value.row, 处理中的点位.Value.col, 样粉瓶点位控制类.点位状态.处理完);
                                break;
                            case "右":
                                样品瓶点位控制类.Set(样粉瓶点位控制类.点位组.右组, 处理中的点位.Value.row, 处理中的点位.Value.col, 样粉瓶点位控制类.点位状态.处理完);
                                break;
                        }
                    }
                    复位运动();
                }
            }
        }

        // 261126-codex修改：为系统复位提供可验证的机械臂初始安全路径。
        private async Task<bool> 机械臂运行到初始安全点Async()
        {
            try
            {
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径)) return false;
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(File.ReadAllText(文件路径));
                var 初始点 = 所有点位数据?.FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == "初始点位");
                var 点位列表 = 初始点?["点位"] as ArrayList;
                if (点位列表 == null || 点位列表.Count == 0) return false;

                // 261126-codex修改：把初始路径转为六轴数组，按机械臂当前位置裁剪回程路径，禁止从未知姿态盲目跳到最远端。
                var 初始路径 = new List<int[]>();
                foreach (var 点位项 in 点位列表)
                {
                    var p = 点位项 as Dictionary<string, object>;
                    if (p == null) continue;
                    初始路径.Add(new[]
                    {
                        Convert.ToInt32(p["关节1"]), Convert.ToInt32(p["关节2"]), Convert.ToInt32(p["关节3"]),
                        Convert.ToInt32(p["关节4"]), Convert.ToInt32(p["关节5"]), Convert.ToInt32(p["关节6"])
                    });
                }
                if (初始路径.Count == 0) return false;
                int[] 零位 = 初始路径[0];
                if (await 机械臂控制类.确认当前安全点Async(零位, "零位"))
                {
                    系统运行日志.信息("复位", "机械臂路径跳过", "六轴实测已在零位，不执行倒序路径");
                    return true;
                }

                int[] 当前点 = await 机械臂控制类.机械臂点位查询();
                if (当前点 == null || 当前点.Length != 6) return false;
                int 路径匹配容差;
                if (!int.TryParse(Setting.ReadItem("机械臂复位路径匹配容差"), out 路径匹配容差) || 路径匹配容差 <= 0) 路径匹配容差 = 1000;

                int 最近索引 = -1;
                long 最近最大关节误差 = long.MaxValue;
                for (int i = 0; i < 初始路径.Count; i++)
                {
                    long 最大关节误差 = 0;
                    for (int j = 0; j < 6; j++)
                        最大关节误差 = Math.Max(最大关节误差, Math.Abs((long)当前点[j] - 初始路径[i][j]));
                    if (最大关节误差 < 最近最大关节误差)
                    {
                        最近最大关节误差 = 最大关节误差;
                        最近索引 = i;
                    }
                }

                if (最近索引 < 0 || 最近最大关节误差 > 路径匹配容差)
                {
                    系统运行日志.警告("复位", "拒绝机械臂盲目回程", $"当前六轴不接近初始路径任何已知点；最近点序号={最近索引 + 1}；最大关节误差={最近最大关节误差}；匹配容差={路径匹配容差}");
                    Priorityqueue.暂停("机械臂当前位置不在已知复位路径附近，请人工复检后再复位");
                    return false;
                }

                var 路径 = new List<Dictionary<string, int>>();
                // 261126-codex修改：零位附近只补回零位；中间点附近从该点回零；只有最远端附近才执行完整倒序路径。
                for (int i = 最近索引; i >= 0; i--)
                {
                    路径.Add(new Dictionary<string, int>
                    {
                        ["关节1"] = 初始路径[i][0], ["关节2"] = 初始路径[i][1], ["关节3"] = 初始路径[i][2],
                        ["关节4"] = 初始路径[i][3], ["关节5"] = 初始路径[i][4], ["关节6"] = 初始路径[i][5]
                    });
                }
                系统运行日志.信息("复位", "机械臂回程路径选择", $"当前位置匹配初始路径第{最近索引 + 1}点；最大关节误差={最近最大关节误差}；将执行{路径.Count}个回程点");
                return await 机械臂控制类.机械臂运行(路径);
            }
            catch (Exception ex)
            {
                系统运行日志.异常("复位", "机械臂初始安全点", ex);
                return false;
            }
        }

        private void 单工位运行(string 样品编号组Key)
        {
            Priorityqueue.添加_Task(async () =>
            {
                try
                {
                    if (!Frm主界面.单工位参数.TryGetValue(样品编号组Key, out var 样品编号列表))
                    {
                        自动化CV测试平台.HumanUi.LocalNotice($"未找到样品编号组：{样品编号组Key}");
                        return;
                    }

                    int 溶剂区 = int.Parse(Setting.ReadItem("溶剂区"));
                    await _1_3工位加液.复位("1");

                    foreach (var 数据 in 样品编号列表)
                    {
                        // 排液
                        await _1_3工位加液.单舵机旋转("3", 0);
                        await _1_3工位加液.单液量设置("1", 数据.孔位.ToString(), 数据.排液量.ToString());

                        // 加液
                        await _1_3工位加液.单舵机旋转("3", 溶剂区);
                        await _1_3工位加液.单液量设置("1", 数据.孔位.ToString(), 数据.加液量.ToString());
                    }

                }
                catch (Exception ex)
                {
                    if (AgentWorkflowBridge.RemoteMode) { Priorityqueue.暂停(ex.Message); throw; }
                            自动化CV测试平台.HumanUi.LocalNotice("加载配置失败：" + ex.Message);
                }
            }, priority: 0);
        }




        #region 初始运动
        public void 初始运动()
        {
            //抓取粉
            Priorityqueue.添加_Task(async () =>
            {
                // 261126-codex修改：开始批次前必须确认夹爪串口配置和寄存器实读均成功。
                bool 夹爪配置状态 = await 机械臂控制类.机械臂串口配置();
                if (!夹爪配置状态) { Priorityqueue.暂停("夹爪串口自动配置失败！"); return; }
                //读取点位文件
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径))
                    return;

                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                if (所有点位数据 == null)
                    return;

                // 找到当前编号的数据块
                var 当前数据块 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == "初始点位");

                if (当前数据块 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                //开始运动夹爪
                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(0);
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); Priorityqueue.暂停("夹爪运动失败！"); return; }

                var 点位列表 = 当前数据块["点位"] as ArrayList;
                if (点位列表 == null)
                    return;

                List<Dictionary<string, int>> 需要执行的点位列表 = new List<Dictionary<string, int>>();
                需要执行的点位列表.Clear();
                foreach (var 点位项 in 点位列表)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());
                    需要执行的点位列表.Add(dict);
                }

                bool 机械臂运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); Priorityqueue.暂停("机械臂运行失败！"); return; }

            }, priority: 0);
        }
        #endregion

        private async Task<bool> 执行视觉检查Async(string 期望类别, string 检查点名称)
        {
            string 图片目录 = Setting.ReadItem("拍照保存路径");
            if (string.IsNullOrWhiteSpace(图片目录))
            {
                图片目录 = Path.Combine(Application.StartupPath, "视觉检查图片");
            }
            if (!Path.IsPathRooted(图片目录))
            {
                图片目录 = Path.Combine(Application.StartupPath, 图片目录);
            }
            Directory.CreateDirectory(图片目录);

            string 安全检查点名称 = string.Concat(
                检查点名称.Select(c => Path.GetInvalidFileNameChars().Contains(c) ? '_' : c));
            string 图片路径 = Path.Combine(
                图片目录,
                $"{DateTime.Now:yyyyMMdd_HHmmss_fff}_{安全检查点名称}.png");

            int 拍照超时毫秒 = 5000;
            int.TryParse(Setting.ReadItem("相机拍照超时ms"), out 拍照超时毫秒);
            if (拍照超时毫秒 <= 0) 拍照超时毫秒 = 5000;

            double 置信度阈值 = 0.80;
            double.TryParse(
                Setting.ReadItem("视觉置信度阈值"),
                System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture,
                out 置信度阈值);
            if (置信度阈值 <= 0 || 置信度阈值 > 1) 置信度阈值 = 0.80;

            相机拍照结果 拍照结果 = await 海康相机控制类.软触发拍照Async(图片路径, 拍照超时毫秒);
            if (!拍照结果.成功)
            {
                写视觉日志(检查点名称, 图片路径, "", 0, false, 拍照结果.错误信息);
                // 261126-codex修改：批次系统日志只记录本次判断和异常，不记录状态轮询。
                系统运行日志.警告("视觉", "拍照失败", $"检查点={检查点名称}；错误={拍照结果.错误信息}");
                return false;
            }

            视觉识别结果 识别结果 = await 视觉识别服务.识别Async(图片路径);
            bool 检查通过 =
                识别结果.成功 &&
                string.Equals(识别结果.类别, 期望类别, StringComparison.OrdinalIgnoreCase) &&
                识别结果.置信度 >= 置信度阈值;

            string 错误 = 识别结果.成功
                ? (检查通过 ? "" : $"期望={期望类别}，实际={识别结果.类别}，置信度={识别结果.置信度:F4}")
                : 识别结果.错误信息;
            写视觉日志(
                检查点名称,
                图片路径,
                识别结果.类别,
                识别结果.置信度,
                检查通过,
                错误);
            // 261126-codex修改：将类别、置信度和最终判断写入同批次系统日志。
            系统运行日志.信息("视觉", "识别判断", $"检查点={检查点名称}；期望={期望类别}；实际={识别结果.类别}；置信度={识别结果.置信度:F4}；结果={(检查通过 ? "通过" : "失败")}；信息={错误}");
            return 检查通过;
        }

        private void 写视觉日志(
            string 检查点,
            string 图片路径,
            string 类别,
            double 置信度,
            bool 通过,
            string 错误)
        {
            try
            {
                string 日志目录 = Path.GetDirectoryName(图片路径);

                string 批次号 =当前批处理批次号;
                if (string.IsNullOrWhiteSpace(批次号))
                {
                    批次号 =DateTime.Now.ToString("yyyyMMdd_HHmmss");
                }

                string 日志路径 = Path.Combine(日志目录, $"视觉检查日志_{批次号}.txt");
                string 行 =
                    $"[{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff}] 检查点={检查点} | " +
                    $"图片={Path.GetFileName(图片路径)} | 类别={类别} | 置信度={置信度:F4} | " +
                    $"结果={(通过 ? "通过" : "失败")} | 信息={错误}{Environment.NewLine}";
                File.AppendAllText(日志路径, 行, Encoding.UTF8);
            }
            catch (Exception ex)
            {
                Console.WriteLine("写入视觉检查日志失败：" + ex.Message);
            }
        }

        private async Task<bool> 三通道分析仪执行(
            string text,
            int 三通道批次序号,
            string[] 三通道样品)
        {
            return await 三通道分析服务.执行Async(
                text,
                三通道样品,
                分析仪参数设置,
                固体加样仪参数记录,
                当前批处理批次号,
                三通道批次序号);
        }

        private async Task<bool> 三通道固定参数分析仪执行(
            string 文件后缀,
            string 参数文件名,
            string 包装键,
            int 三通道批次序号,
            string[] 三通道样品)
        {
            string 参数路径 = Path.Combine(Application.StartupPath, 参数文件名);
            if (!File.Exists(参数路径))
            {
                Console.WriteLine("分析仪参数文件不存在：" + 参数路径);
                return false;
            }

            分析仪参数 固定参数 = null;
            try
            {
                string json = File.ReadAllText(参数路径, Encoding.UTF8);
                var serializer = new JavaScriptSerializer();
                var root = serializer.Deserialize<Dictionary<string, object>>(json);
                if (root != null && root.TryGetValue(包装键, out object inner))
                {
                    固定参数 = serializer.Deserialize<分析仪参数>(serializer.Serialize(inner));
                }
                else
                {
                    固定参数 = serializer.Deserialize<分析仪参数>(json);
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine("加载分析仪固定参数失败：" + ex.Message);
                return false;
            }
            if (固定参数 == null) return false;

            var 参数映射 = new Dictionary<string, 分析仪参数>();
            foreach (string 样品 in 三通道样品.Where(x => !string.IsNullOrWhiteSpace(x)))
            {
                参数映射[样品] = 固定参数;
            }

            return await 三通道分析服务.执行Async(
                文件后缀,
                三通道样品,
                参数映射,
                new Dictionary<string, List<Dictionary<string, double>>>(),
                当前批处理批次号,
                三通道批次序号);
        }

        [Obsolete("保留用于旧流程对照；自动主流程已改用三通道分析仪执行。")]
        private async Task 分析仪执行(string text)
        {

            for (int i = 0; i < 3; i++)
            {
                int capturedDeviceId = i + 1;

                int deviceId = capturedDeviceId;

                bool hasReceivedData = false;
                double emptyDataDuration = 0;

                DateTime startTime = DateTime.Now;
                const int timeoutSeconds = 30;

                string 保存路径 = Setting.ReadItem("分析仪保存路径");

                if (!Directory.Exists(保存路径))
                {
                    Directory.CreateDirectory(保存路径);
                }

                string filename = $"设备{deviceId}.csv";
                string 固体加样仪加粉文件路径 = $"设备{deviceId}.csv";
                分析仪参数 参数;
                string 样瓶编号;

                switch (deviceId)
                {
                    case 1:
                        样瓶编号 = 三工位一号样粉瓶编号;
                        break;
                    case 2:
                        样瓶编号 = 三工位二号样粉瓶编号;
                        break;
                    case 3:
                        样瓶编号 = 三工位三号样粉瓶编号;
                        break;
                    default:
                        Console.WriteLine("错误：无效的 deviceId！");
                        return;
                }

                if (string.IsNullOrWhiteSpace(样瓶编号))
                {
                    Console.WriteLine($"设备【{deviceId}】样瓶编号为空，任务终止");
                    return;
                }

                filename = $"{样瓶编号}{text??"样品"}.csv";
                固体加样仪加粉文件路径 = $"{样瓶编号}固体加粉参数.csv";

                if (!分析仪参数设置.TryGetValue(样瓶编号, out 参数))
                {
                    Console.WriteLine($"设备【{deviceId}】未找到对应的分析仪参数，任务终止");
                    return;
                }

                ExperimentType experimentType = ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight;

                分析仪控制类.StartExperimentByThread(experimentType, deviceId, 参数);
                //Thread.Sleep(3000);  xwz-change1
                await Task.Delay(3000);

                List<string> dataLines = new List<string>();

                while (true)
                {
                    if (!hasReceivedData && (DateTime.Now - startTime).TotalSeconds >= timeoutSeconds)
                    {
                        Console.WriteLine($"设备【{deviceId}】30秒内未接收到任何数据，任务终止");
                        break;
                    }

                    (float[] Time, float[] E, float[] I) = await 分析仪控制类.ShowExperimentDataAsync(deviceId);

                    bool allEmpty = (Time == null || Time.Length == 0) &&
                                    (E == null || E.Length == 0) &&
                                    (I == null || I.Length == 0);

                    if (allEmpty)
                    {
                        if (hasReceivedData)
                        {
                            emptyDataDuration += 300;
                            Console.WriteLine($"设备【{deviceId}】数据为空，已接收过数据，累计空数据时长: {emptyDataDuration} ms");

                            if (emptyDataDuration >= 3000)
                            {
                                Console.WriteLine($"设备【{deviceId}】接收过数据，之后连续 3 秒无数据，任务终止");
                                break;
                            }
                        }
                        else
                        {
                            Console.WriteLine($"设备【{deviceId}】数据为空，尚未接收到有效数据，不计时");
                        }

                        await Task.Delay(300);
                        continue;
                    }

                    hasReceivedData = true;
                    emptyDataDuration = 0;

                    for (int idx = 0; idx < E.Length; idx++)
                    {
                        double Evalue = E[idx];
                        double Ivalue = I[idx];

                        Console.WriteLine($"设备【{deviceId}】E: {Evalue}, I: {Ivalue}");

                        dataLines.Add($"{Time[idx]},{Evalue},{Ivalue}");
                    }

                    await Task.Delay(300);
                }

                if (dataLines.Count > 0)
                {
                    try
                    {
                        string fullPath = Path.Combine(保存路径, filename);

                        using (StreamWriter writer = new StreamWriter(fullPath, false, Encoding.UTF8))
                        {
                            writer.WriteLine("Time,E,I");
                            foreach (var line in dataLines)
                            {
                                writer.WriteLine(line);
                            }
                        }

                        Console.WriteLine($"[设备{deviceId}] 数据已保存：{fullPath}");
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine($"[设备{deviceId}] 保存 CSV 失败: {ex.Message}");
                    }
                }
                else
                {
                    Console.WriteLine($"[设备{deviceId}] 无有效数据，不保存文件");
                }

                try
                {
                    string 参数保存路径 = Path.Combine(保存路径, 固体加样仪加粉文件路径);

                    if (固体加样仪参数记录.TryGetValue(样瓶编号, out var 参数记录列表) &&
                        参数记录列表 != null &&
                        参数记录列表.Count > 0)
                    {
                        using (StreamWriter writer = new StreamWriter(参数保存路径, false, Encoding.UTF8))
                        {
                            writer.WriteLine("序号," + string.Join(",", 参数记录列表[0].Keys));

                            int rowIndex = 1;
                            foreach (var 记录项 in 参数记录列表)
                            {
                                var values = 记录项.Values.Select(v => v.ToString("F3"));
                                writer.WriteLine($"{rowIndex}," + string.Join(",", values));
                                rowIndex++;
                            }
                        }

                        Console.WriteLine($"[设备{deviceId}] 固体加样仪参数已保存：{参数保存路径}");
                    }
                    else
                    {
                        Console.WriteLine($"[设备{deviceId}] 无固体加样仪参数记录，不保存文件");
                    }
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"[设备{deviceId}] 保存固体加样仪参数失败: {ex.Message}");
                }

                Console.WriteLine($"设备【{deviceId}】实验任务已自动结束");
                //xwz-增加Delay
                await Task.Delay(3000);
            }
        }

        //20260123xwz-增加酸洗的电解流程（start）
        private async Task 酸洗分析仪执行(string text)
        {

            for (int i = 0; i < 3; i++)
            {
                int capturedDeviceId = i + 1;

                int deviceId = capturedDeviceId;

                bool hasReceivedData = false;
                double emptyDataDuration = 0;

                DateTime startTime = DateTime.Now;
                const int timeoutSeconds = 30;

                string 保存路径 = Setting.ReadItem("分析仪保存路径");

                if (!Directory.Exists(保存路径))
                {
                    Directory.CreateDirectory(保存路径);
                }

                string filename = $"设备{deviceId}.csv";
                分析仪参数 酸洗参数;
                string 样瓶编号;

                switch (deviceId)
                {
                    case 1:
                        样瓶编号 = 三工位一号样粉瓶编号;
                        break;
                    case 2:
                        样瓶编号 = 三工位二号样粉瓶编号;
                        break;
                    case 3:
                        样瓶编号 = 三工位三号样粉瓶编号;
                        break;
                    default:
                        Console.WriteLine("错误：无效的 deviceId！");
                        return;
                }

                if (string.IsNullOrWhiteSpace(样瓶编号))
                {
                    Console.WriteLine($"设备【{deviceId}】样瓶编号为空，任务终止");
                    return;
                }

                filename = $"{样瓶编号}{text ?? "样品"}.csv";

                // 读取并填充 酸洗参数
                酸洗参数 = null;
                string 酸洗参数文件 = Path.Combine(Application.StartupPath, "酸洗分析仪参数.json");

                if (File.Exists(酸洗参数文件))
                {
                    try
                    {
                        string jsonParam = File.ReadAllText(酸洗参数文件, Encoding.UTF8);
                        var serializer = new JavaScriptSerializer();

                        try
                        {
                            // 先尝试解析为包含 "酸洗分析仪参数" 的字典
                            var root = serializer.Deserialize<Dictionary<string, object>>(jsonParam);
                            if (root != null && root.TryGetValue("酸洗分析仪参数", out var inner))
                            {
                                // 将 inner 再序列化回 JSON，再反序列化为 分析仪参数
                                string innerJson = serializer.Serialize(inner);
                                酸洗参数 = serializer.Deserialize<分析仪参数>(innerJson);
                            }
                            else
                            {
                                // 如果不是包裹结构，尝试直接解析为 分析仪参数 对象
                                酸洗参数 = serializer.Deserialize<分析仪参数>(jsonParam);
                            }
                        }
                        catch (Exception exParse)
                        {
                            Console.WriteLine("解析酸洗参数时出错: " + exParse.Message);
                            try
                            {
                                var serializer2 = new JavaScriptSerializer();
                                酸洗参数 = serializer2.Deserialize<分析仪参数>(jsonParam);
                            }
                            catch (Exception ex2)
                            {
                                Console.WriteLine("再次尝试反序列化为分析仪参数失败: " + ex2.Message);
                            }
                        }
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine("读取酸洗参数文件失败: " + ex.Message);
                    }
                }
                else
                {
                    Console.WriteLine("酸洗参数文件不存在: " + 酸洗参数文件);
                }

                if (酸洗参数 == null)
                {
                    Console.WriteLine($"设备【{deviceId}】未能加载酸洗参数，任务终止");
                    return;
                }

                ExperimentType experimentType = ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight;

                分析仪控制类.StartExperimentByThread(experimentType, deviceId, 酸洗参数);
                //Thread.Sleep(3000);  xwz-change1
                await Task.Delay(3000);

                List<string> dataLines = new List<string>();

                while (true)
                {
                    if (!hasReceivedData && (DateTime.Now - startTime).TotalSeconds >= timeoutSeconds)
                    {
                        Console.WriteLine($"设备【{deviceId}】30秒内未接收到任何数据，任务终止");
                        break;
                    }

                    (float[] Time, float[] E, float[] I) = await 分析仪控制类.ShowExperimentDataAsync(deviceId);

                    bool allEmpty = (Time == null || Time.Length == 0) &&
                                    (E == null || E.Length == 0) &&
                                    (I == null || I.Length == 0);

                    if (allEmpty)
                    {
                        if (hasReceivedData)
                        {
                            emptyDataDuration += 300;
                            Console.WriteLine($"设备【{deviceId}】数据为空，已接收过数据，累计空数据时长: {emptyDataDuration} ms");

                            if (emptyDataDuration >= 3000)
                            {
                                Console.WriteLine($"设备【{deviceId}】接收过数据，之后连续 3 秒无数据，任务终止");
                                break;
                            }
                        }
                        else
                        {
                            Console.WriteLine($"设备【{deviceId}】数据为空，尚未接收到有效数据，不计时");
                        }

                        await Task.Delay(300);
                        continue;
                    }

                    hasReceivedData = true;
                    emptyDataDuration = 0;

                    for (int idx = 0; idx < E.Length; idx++)
                    {
                        double Evalue = E[idx];
                        double Ivalue = I[idx];

                        Console.WriteLine($"设备【{deviceId}】E: {Evalue}, I: {Ivalue}");

                        dataLines.Add($"{Time[idx]},{Evalue},{Ivalue}");
                    }

                    await Task.Delay(300);
                }

                if (dataLines.Count > 0)
                {
                    try
                    {
                        string fullPath = Path.Combine(保存路径, filename);

                        using (StreamWriter writer = new StreamWriter(fullPath, false, Encoding.UTF8))
                        {
                            writer.WriteLine("Time,E,I");
                            foreach (var line in dataLines)
                            {
                                writer.WriteLine(line);
                            }
                        }

                        Console.WriteLine($"[设备{deviceId}] 数据已保存：{fullPath}");
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine($"[设备{deviceId}] 保存 CSV 失败: {ex.Message}");
                    }
                }
                else
                {
                    Console.WriteLine($"[设备{deviceId}] 无有效数据，不保存文件");
                }

                Console.WriteLine($"设备【{deviceId}】实验任务已自动结束");
                //xwz-增加Delay
                await Task.Delay(3000);
            }
        }
        //20260123xwz-增加酸洗的电解流程（end）

        //20260126xwz-增加参比的电解流程（start）
        private async Task 参比分析仪执行(string text)
        {

            for (int i = 0; i < 3; i++)
            {
                int capturedDeviceId = i + 1;

                int deviceId = capturedDeviceId;

                bool hasReceivedData = false;
                double emptyDataDuration = 0;

                DateTime startTime = DateTime.Now;
                const int timeoutSeconds = 30;

                string 保存路径 = Setting.ReadItem("分析仪保存路径");

                if (!Directory.Exists(保存路径))
                {
                    Directory.CreateDirectory(保存路径);
                }

                string filename = $"设备{deviceId}.csv";
                分析仪参数 参比参数;
                string 样瓶编号;

                switch (deviceId)
                {
                    case 1:
                        样瓶编号 = 三工位一号样粉瓶编号;
                        break;
                    case 2:
                        样瓶编号 = 三工位二号样粉瓶编号;
                        break;
                    case 3:
                        样瓶编号 = 三工位三号样粉瓶编号;
                        break;
                    default:
                        Console.WriteLine("错误：无效的 deviceId！");
                        return;
                }

                if (string.IsNullOrWhiteSpace(样瓶编号))
                {
                    Console.WriteLine($"设备【{deviceId}】样瓶编号为空，任务终止");
                    return;
                }

                filename = $"{样瓶编号}{text ?? "样品"}.csv";

                // 读取并填充 参比参数
                参比参数 = null;
                string 参比参数文件 = Path.Combine(Application.StartupPath, "参比分析仪参数.json");

                if (File.Exists(参比参数文件))
                {
                    try
                    {
                        string jsonParam = File.ReadAllText(参比参数文件, Encoding.UTF8);
                        var serializer = new JavaScriptSerializer();

                        try
                        {
                            // 先尝试解析为包含 "参比分析仪参数" 的字典
                            var root = serializer.Deserialize<Dictionary<string, object>>(jsonParam);
                            if (root != null && root.TryGetValue("参比分析仪参数", out var inner))
                            {
                                // 将 inner 再序列化回 JSON，再反序列化为 分析仪参数
                                string innerJson = serializer.Serialize(inner);
                                参比参数 = serializer.Deserialize<分析仪参数>(innerJson);
                            }
                            else
                            {
                                // 如果不是包裹结构，尝试直接解析为 分析仪参数 对象
                                参比参数 = serializer.Deserialize<分析仪参数>(jsonParam);
                            }
                        }
                        catch (Exception exParse)
                        {
                            Console.WriteLine("解析参比参数时出错: " + exParse.Message);
                            try
                            {
                                var serializer2 = new JavaScriptSerializer();
                                参比参数 = serializer2.Deserialize<分析仪参数>(jsonParam);
                            }
                            catch (Exception ex2)
                            {
                                Console.WriteLine("再次尝试反序列化为分析仪参数失败: " + ex2.Message);
                            }
                        }
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine("读取参比参数文件失败: " + ex.Message);
                    }
                }
                else
                {
                    Console.WriteLine("参比参数文件不存在: " + 参比参数文件);
                }

                if (参比参数 == null)
                {
                    Console.WriteLine($"设备【{deviceId}】未能加载酸洗参数，任务终止");
                    return;
                }

                ExperimentType experimentType = ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight;

                分析仪控制类.StartExperimentByThread(experimentType, deviceId, 参比参数);
                //Thread.Sleep(3000);  xwz-change1
                await Task.Delay(3000);

                List<string> dataLines = new List<string>();

                while (true)
                {
                    if (!hasReceivedData && (DateTime.Now - startTime).TotalSeconds >= timeoutSeconds)
                    {
                        Console.WriteLine($"设备【{deviceId}】30秒内未接收到任何数据，任务终止");
                        break;
                    }

                    (float[] Time, float[] E, float[] I) = await 分析仪控制类.ShowExperimentDataAsync(deviceId);

                    bool allEmpty = (Time == null || Time.Length == 0) &&
                                    (E == null || E.Length == 0) &&
                                    (I == null || I.Length == 0);

                    if (allEmpty)
                    {
                        if (hasReceivedData)
                        {
                            emptyDataDuration += 300;
                            Console.WriteLine($"设备【{deviceId}】数据为空，已接收过数据，累计空数据时长: {emptyDataDuration} ms");

                            if (emptyDataDuration >= 3000)
                            {
                                Console.WriteLine($"设备【{deviceId}】接收过数据，之后连续 3 秒无数据，任务终止");
                                break;
                            }
                        }
                        else
                        {
                            Console.WriteLine($"设备【{deviceId}】数据为空，尚未接收到有效数据，不计时");
                        }

                        await Task.Delay(300);
                        continue;
                    }

                    hasReceivedData = true;
                    emptyDataDuration = 0;

                    for (int idx = 0; idx < E.Length; idx++)
                    {
                        double Evalue = E[idx];
                        double Ivalue = I[idx];

                        Console.WriteLine($"设备【{deviceId}】E: {Evalue}, I: {Ivalue}");

                        dataLines.Add($"{Time[idx]},{Evalue},{Ivalue}");
                    }

                    await Task.Delay(300);
                }

                if (dataLines.Count > 0)
                {
                    try
                    {
                        string fullPath = Path.Combine(保存路径, filename);

                        using (StreamWriter writer = new StreamWriter(fullPath, false, Encoding.UTF8))
                        {
                            writer.WriteLine("Time,E,I");
                            foreach (var line in dataLines)
                            {
                                writer.WriteLine(line);
                            }
                        }

                        Console.WriteLine($"[设备{deviceId}] 数据已保存：{fullPath}");
                    }
                    catch (Exception ex)
                    {
                        Console.WriteLine($"[设备{deviceId}] 保存 CSV 失败: {ex.Message}");
                    }
                }
                else
                {
                    Console.WriteLine($"[设备{deviceId}] 无有效数据，不保存文件");
                }

                Console.WriteLine($"设备【{deviceId}】实验任务已自动结束");
                //xwz-增加Delay
                await Task.Delay(3000);
            }
        }
        //20260126xwz-增加参比的电解流程（end）
        public async void 复位运动()
        {
            Priorityqueue.添加_Task(async () =>
            {
                //读取点位文件
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径))
                    return;

                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                if (所有点位数据 == null)
                    return;

                // 找到当前编号的数据块
                var 当前数据块 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == "初始点位");

                if (当前数据块 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                //开始运动夹爪复位
                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(0);
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪复位失败!"); Priorityqueue.暂停("夹爪复位失败！"); return; }

                // 261126-codex修改：正常批次结束复位与人工复位共用零位实测判断，已在零位时不得再次执行倒序路径。
                bool 机械臂运行状态 = await 机械臂运行到初始安全点Async();
                if (!机械臂运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); Priorityqueue.暂停("机械臂运动失败！"); return; }

                //开始运动滑台复位
                bool 滑台状态 = await 滑台.回原点();
                if (!滑台状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------滑台复位失败!"); return; }

                bool 复位状态 = await 固体加样仪.舱门复位();
                if (!复位状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------固体加样仪复位失败!"); return; }

                dictionary.Clear();

            }, priority: 0);
        }
        #region 机械臂抓
        // 261126-codex修改：统一读取“整圈+圈内脉冲”，避免自动流程忽略点位文件中的圈内脉冲。
        private static double 读取滑台目标圈数(Dictionary<string, object> 点位数据, double 追加圈数 = 0)
        {
            double 整圈 = Convert.ToDouble(点位数据["滑台"]);
            double 圈内脉冲 = 点位数据.ContainsKey("圈内脉冲") ? Convert.ToDouble(点位数据["圈内脉冲"]) : 0;
            if (圈内脉冲 < 0 || 圈内脉冲 >= 10000) throw new InvalidOperationException("圈内脉冲必须在0到9999之间");
            return 整圈 + 圈内脉冲 / 10000d + 追加圈数;
        }

        private void 机械臂抓(string 抓取编号, string 退回编号, int 列数, int 夹爪力矩 = 255)
        {
            //抓取粉
            Priorityqueue.添加_Task(async () =>
            {
                //读取点位文件
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径))
                    return;

                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                if (所有点位数据 == null)
                    return;

                // 找到当前编号的数据块
                var 当前数据块 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 抓取编号);

                if (当前数据块 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                //开始运动夹爪
                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(int.Parse(当前数据块["夹爪"].ToString()), 夹爪力矩);
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); Priorityqueue.暂停("夹爪松开失败！"); return; }

                //开始运动滑台
                if (抓取编号.Contains("样品瓶"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te样粉.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作，禁止机械臂继续运行。
                }
                else if (抓取编号.Contains("粉桶架"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te粉桶.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }
                else if (抓取编号.Contains("金属浴"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(tb金属域间隔.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }
                else
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }


                var 点位列表 = 当前数据块["点位"] as ArrayList;
                if (点位列表 == null)
                    return;

                List<Dictionary<string, int>> 需要执行的点位列表 = new List<Dictionary<string, int>>();
                需要执行的点位列表.Clear();
                foreach (var 点位项 in 点位列表)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());
                    需要执行的点位列表.Add(dict);
                }

                bool 机械臂运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); Priorityqueue.暂停("机械臂运动失败！"); return; }

                //夹爪开始夹取
                bool 夹爪运行状态 = await 机械臂控制类.夹爪夹住(255, 夹爪力矩);
                if (!夹爪运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------夹爪运动失败!"); Priorityqueue.暂停("夹爪运动失败！"); return; }

                // 找到当前编号的数据块
                var 取第1排样品瓶 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 退回编号);

                if (取第1排样品瓶 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }
                var 取的点位 = 取第1排样品瓶["点位"] as ArrayList;

                需要执行的点位列表.Clear();
                foreach (var 点位项 in 取的点位)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());
                    需要执行的点位列表.Add(dict);
                }

                bool 机械臂取运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂取运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂取运动失败!"); Priorityqueue.暂停("机械臂取运动失败！"); return; }

            }, priority: 0);
        }
        #endregion
        #region 机械臂放
        private void 机械臂放(string 目标编号, string 退回编号, int 列数)
        {
            //放到指定位置
            Priorityqueue.添加_Task(async () =>
            {
                //读取点位文件
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径))
                    return;

                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                if (所有点位数据 == null)
                    return;

                // 找到当前编号的数据块
                var 当前数据块 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 目标编号);

                if (当前数据块 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                if (目标编号.Contains("样品瓶"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te样粉.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：保留队列并暂停，避免清队列后当前动作继续。
                }
                else if (目标编号.Contains("粉桶架"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te粉桶.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：保留队列并暂停。
                }
                else if (目标编号.Contains("金属浴"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(tb金属域间隔.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：保留队列并暂停。
                }
                else
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：保留队列并暂停。
                }

                var 点位列表 = 当前数据块["点位"] as ArrayList;
                if (点位列表 == null)
                    return;

                List<Dictionary<string, int>> 需要执行的点位列表 = new List<Dictionary<string, int>>();
                需要执行的点位列表.Clear();
                foreach (var 点位项 in 点位列表)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());
                    需要执行的点位列表.Add(dict);
                }
                bool 机械臂运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); Priorityqueue.清空队列(); return; }

                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(int.Parse(当前数据块["夹爪"].ToString()));
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); Priorityqueue.清空队列(); return; }

                // 找到当前编号的数据块
                var 取样品瓶 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 退回编号);

                if (取样品瓶 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                var 取点位列表 = 取样品瓶["点位"] as ArrayList;

                需要执行的点位列表.Clear();
                foreach (var 点位项 in 取点位列表)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());
                    需要执行的点位列表.Add(dict);
                }
                bool 机械臂取运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂取运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); Priorityqueue.清空队列(); return; }

            }, priority: 0);
        }
        #endregion

        #region 粉桶架放
        private void 粉桶架放(string 目标编号, string 退回编号, int 列数)
        {
            //放到指定位置
            Priorityqueue.添加_Task(async () =>
            {
                //读取点位文件
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");
                if (!File.Exists(文件路径))
                    return;

                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                var 所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                if (所有点位数据 == null)
                    return;

                // 找到当前编号的数据块
                var 当前数据块 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 目标编号);

                if (当前数据块 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                if (目标编号.Contains("样品瓶"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te样粉.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }
                else if (目标编号.Contains("粉桶架"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(te粉桶.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }
                else if (目标编号.Contains("金属域"))
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块, 列数 * double.Parse(tb金属域间隔.Text)); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }
                else
                {
                    double 计算数据 = 读取滑台目标圈数(当前数据块); // 261126-codex修改：包含保存的圈内脉冲。
                    int 整数部分 = (int)Math.Floor(计算数据);
                    double 小数部分 = 计算数据 - 整数部分;

                    bool 滑台完成状态 = await 滑台.设置位置(整数部分, (int)(小数部分 * 10000));
                    if (!滑台完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------滑台运行失败!"); Priorityqueue.暂停("滑台运行失败！"); return; } // 261126-codex修改：滑台失败立即终止当前动作。
                }

                var 点位列表 = 当前数据块["点位"] as ArrayList;
                if (点位列表 == null)
                    return;

                List<Dictionary<string, int>> 需要执行的点位列表 = new List<Dictionary<string, int>>();
                需要执行的点位列表.Clear();
                for (int i = 点位列表.Count - 1; i >= 0; i--)
                {
                    var 数据字典 = 点位列表[i] as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());

                    需要执行的点位列表.Add(dict);
                }

                bool 机械臂运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); return; }

                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(int.Parse(当前数据块["夹爪"].ToString()));
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); return; }

                // 找到当前编号的数据块
                var 取样品瓶 = 所有点位数据
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 退回编号);

                if (取样品瓶 == null) { 自动化CV测试平台.HumanUi.LocalNotice("读取点位数据失败"); return; }

                var 取点位列表 = 取样品瓶["点位"] as ArrayList;

                需要执行的点位列表.Clear();
                for (int i = 取点位列表.Count - 1; i >= 0; i--)
                {
                    var 数据字典 = 取点位列表[i] as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    Dictionary<string, int> dict = new Dictionary<string, int>();
                    dict["关节1"] = int.Parse(数据字典["关节1"].ToString());
                    dict["关节2"] = int.Parse(数据字典["关节2"].ToString());
                    dict["关节3"] = int.Parse(数据字典["关节3"].ToString());
                    dict["关节4"] = int.Parse(数据字典["关节4"].ToString());
                    dict["关节5"] = int.Parse(数据字典["关节5"].ToString());
                    dict["关节6"] = int.Parse(数据字典["关节6"].ToString());

                    需要执行的点位列表.Add(dict);
                }

                bool 机械臂取运行状态 = await 机械臂控制类.机械臂运行(需要执行的点位列表);
                if (!机械臂取运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动--------------机械臂运动失败!"); return; }

            }, priority: 0);
        }
        #endregion

        private void bt_复位_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm主界面.bt_复位_Click")) return;
            Ps_复位_method();
        }


        public 运动状态 YdZt(string json)
        {
            Console.WriteLine($"返回数据{json}");
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<运动状态>(json);
        }

        private void button1_Click(object sender, EventArgs e)
        {
            Frm分析仪 frm = new Frm分析仪();
            frm.ShowDialog();
        }

        private void button2_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm主界面.button2_Click")) return;
            //for (int i = 0; i < 3; i++)
            //{
            //    // 为每个设备创建独立的状态变量
            //    int deviceId = i + 1;
            //    bool hasReceivedData = false;
            //    double emptyDataDuration = 0;

            //    DateTime startTime = DateTime.Now;
            //    const int timeoutSeconds = 30;

            //    // 获取保存路径（在任务外部获取，避免多次访问配置文件）
            //    string 保存路径 = Setting.ReadItem("分析仪保存路径");

            //    // 确保目录存在
            //    if (!Directory.Exists(保存路径))
            //    {
            //        Directory.CreateDirectory(保存路径);
            //    }

            //    Task.Run(async () =>
            //    {
            //        ExperimentType experimentType = ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight;

            //        分析仪控制类.StartExperimentByThread(experimentType, deviceId);
            //        Thread.Sleep(3000);

            //        // 为当前设备创建数据收集列表
            //        List<string> dataLines = new List<string>();
            //        bool isFirstData = true;

            //        while (true)
            //        {
            //            // 检查超时（从未接收到任何数据）
            //            if (!hasReceivedData && (DateTime.Now - startTime).TotalSeconds >= timeoutSeconds)
            //            {
            //                Console.WriteLine($"设备【{deviceId}】30秒内未接收到任何数据，任务终止");
            //                break;
            //            }

            //            // 获取设备专属数据
            //            (float[] Time, float[] E, float[] I) = await 分析仪控制类.ShowExperimentDataAsync(deviceId);

            //            bool allEmpty = (Time == null || Time.Length == 0) &&
            //                            (E == null || E.Length == 0) &&
            //                            (I == null || I.Length == 0);

            //            if (allEmpty)
            //            {
            //                if (hasReceivedData)
            //                {
            //                    emptyDataDuration += 300;
            //                    Console.WriteLine($"设备【{deviceId}】数据为空，已接收过数据，累计空数据时长: {emptyDataDuration} ms");

            //                    if (emptyDataDuration >= 3000)
            //                    {
            //                        Console.WriteLine($"设备【{deviceId}】接收过数据，之后连续 3 秒无数据，任务终止");
            //                        break;
            //                    }
            //                }
            //                else
            //                {
            //                    Console.WriteLine($"设备【{deviceId}】数据为空，尚未接收到有效数据，不计时");
            //                }

            //                await Task.Delay(300);
            //                continue;
            //            }

            //            // 标记已接收到数据
            //            hasReceivedData = true;
            //            emptyDataDuration = 0;

            //            // 处理并保存设备专属数据
            //            for (int idx = 0; idx < E.Length; idx++)
            //            {
            //                double Evalue = E[idx];
            //                double Ivalue = I[idx];

            //                Console.WriteLine($"设备【{deviceId}】E: {Evalue}, I: {Ivalue}");

            //                // 添加到数据列表
            //                dataLines.Add($"{Time[idx]},{Evalue},{Ivalue}");
            //            }

            //            try
            //            {
            //                // 确定文件名（根据设备ID）
            //                string filename = $"设备{deviceId}.csv";

            //                // 使用样粉瓶编号（如果可用）
            //                switch (deviceId)
            //                {
            //                    case 1:
            //                        filename = $"{三工位一号样粉瓶编号}样粉瓶.csv";
            //                        break;
            //                    case 2:
            //                        filename = $"{三工位二号样粉瓶编号}样粉瓶.csv";
            //                        break;
            //                    case 3:
            //                        filename = $"{三工位三号样粉瓶编号}样粉瓶.csv";
            //                        break;
            //                }

            //                string fullPath = Path.Combine(保存路径, filename);

            //                // 保存数据（覆盖写入）
            //                using (StreamWriter writer = new StreamWriter(fullPath, false, Encoding.UTF8))
            //                {
            //                    // 如果是第一次写入数据，添加标题行
            //                    if (isFirstData)
            //                    {
            //                        writer.WriteLine("Time,E,I");
            //                        isFirstData = false;
            //                    }

            //                    // 写入所有数据行
            //                    foreach (var line in dataLines)
            //                    {
            //                        writer.WriteLine(line);
            //                    }
            //                }

            //                Console.WriteLine($"[设备{deviceId}] 数据已保存：{fullPath}");
            //            }
            //            catch (Exception ex)
            //            {
            //                Console.WriteLine($"[设备{deviceId}] 保存 CSV 失败: {ex.Message}");
            //            }

            //            await Task.Delay(300);
            //        }

            //        Console.WriteLine($"设备【{deviceId}】实验任务已自动结束");
            //    });
            //}
            样品瓶点位控制类.Set(样粉瓶点位控制类.点位组.左组, 1, 1, 样粉瓶点位控制类.点位状态.处理中);
            var 处理中的点位 = 样品瓶点位控制类.FindFirstBy状态(样粉瓶点位控制类.点位状态.处理中);
            Console.WriteLine();
        }

        private void button3_Click(object sender, EventArgs e)
        {
            单工位运行("左1-1");
        }

        private void 鼠标按下(object sender, MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                ReleaseCapture(); // 释放当前控件的鼠标控制
                SendMessage(this.Handle, WM_NCLBUTTONDOWN, HT_CAPTION, 0); // 发送移动窗口的消息
            }
        }
    }

    public class 分析仪参数
    {
        public bool 是否使用初始电位 { get; set; }

        public float 开始电位 { get; set; }

        public int 开始电位的参考类型 { get; set; }

        public float 顶点电位1 { get; set; }

        public int 顶点电位1参考类型 { get; set; }

        public float 顶点电位2 { get; set; }

        public int 顶点电位2参考类型 { get; set; }

        public bool 是否使用最终电位 { get; set; }

        public float 最终电位 { get; set; }

        public int 最终电位参考类型 { get; set; }

        public float 扫描速率 { get; set; }

        public int 扫描圈数 { get; set; }

        public int 电压量程是否自动 { get; set; }

        public string 电压量程 { get; set; }

        public int 电流量程是否自动 { get; set; }

        public string 电流量程 { get; set; }

        public int 电压滤波是否自动 { get; set; }

        public string 电压滤波 { get; set; }

        public int 电流滤波是否自动 { get; set; }

        public string 电流滤波 { get; set; }

        public float 静置时间 { get; set; }

        public float 电位间隔 { get; set; }

    }

    public class 单工位数据
    {
        public double 孔位 { get; set; }
        public double 排液量 { get; set; }
        public double 加液量 { get; set; }
    }
}
