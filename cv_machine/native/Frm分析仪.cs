using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Windows.Forms.DataVisualization.Charting;
using ECCore;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm分析仪 : Form
    {
        public bool 接收数据状态 = false;
        public Frm分析仪()
        {
            InitializeComponent();
        }
        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }
        private void AddLegendOnlySeries(string name, Color color)
        {
            var series = new Series(name);
            series.ChartType = SeriesChartType.Line;
            series.Color = color;
            series.BorderWidth = 2;
            ch折线图.Series.Add(series);
        }
        private readonly Random rnd = new Random();

        private Color GetRandomDistinctColor()
        {
            return DistinctColors[rnd.Next(DistinctColors.Length)];
        }

        // 随机颜色生成器
        private static readonly Color[] DistinctColors = new Color[]
        {
            Color.Red,
            Color.Green,
            Color.Blue,
            Color.Orange,
            Color.Purple,
            Color.Teal,
            Color.Brown,
            Color.Cyan,
            Color.Magenta,
            Color.Gold,
            Color.DarkBlue,
            Color.DarkGreen,
            Color.DarkRed,
            Color.DarkOrange,
            Color.DarkCyan,
            Color.Olive
        };
        private void bt保存_Click(object sender, EventArgs e)
        {
            using (SaveFileDialog saveFileDialog = new SaveFileDialog())
            {
                saveFileDialog.Filter = "CSV 文件 (*.csv)|*.csv";
                saveFileDialog.Title = "保存图表数据";
                saveFileDialog.FileName = "chart_data.csv";

                if (saveFileDialog.ShowDialog() == DialogResult.OK)
                {
                    string filePath = saveFileDialog.FileName;

                    try
                    {
                        using (StreamWriter writer = new StreamWriter(filePath, false, Encoding.UTF8))
                        {
                            // 写入表头：SeriesName,X,Y
                            writer.WriteLine("Series,X,Y");

                            foreach (Series series in ch折线图.Series)
                            {
                                if (series.Points.Count > 0)
                                {
                                    foreach (DataPoint point in series.Points)
                                    {
                                        double x = point.XValue;
                                        double y = point.YValues[0];
                                        writer.WriteLine($"{series.Name},{x},{y}");
                                    }
                                }
                                else
                                {
                                    // 图例1 没有数据也写一行
                                    writer.WriteLine($"{series.Name},,");
                                }
                            }
                        }

                        自动化CV测试平台.HumanUi.LocalNotice("图表数据已成功保存！", "保存成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    }
                    catch (Exception ex)
                    {
                        自动化CV测试平台.HumanUi.LocalNotice($"保存失败：{ex.Message}", "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    }
                }
            }
        }

        private void bt打开_Click(object sender, EventArgs e)
        {
            using (OpenFileDialog openFileDialog = new OpenFileDialog())
            {
                openFileDialog.Filter = "CSV 文件 (*.csv)|*.csv";
                openFileDialog.Title = "打开图表数据文件";

                if (openFileDialog.ShowDialog() == DialogResult.OK)
                {
                    string filePath = openFileDialog.FileName;

                    try
                    {
                        ch折线图.Series.Clear();

                        Series series = new Series("E-I 曲线");
                        series.ChartType = SeriesChartType.Line;
                        series.BorderWidth = 2;
                        series.Color = Color.Blue;

                        using (StreamReader reader = new StreamReader(filePath, Encoding.UTF8))
                        {
                            string line;
                            bool isFirstLine = true;

                            while ((line = reader.ReadLine()) != null)
                            {
                                if (isFirstLine)
                                {
                                    isFirstLine = false;
                                    continue;
                                }

                                var parts = line.Split(',');
                                if (parts.Length >= 3)
                                {
                                    string ePart = parts[1].Trim();
                                    string iPart = parts[2].Trim();

                                    if (double.TryParse(ePart, out double eValue) && double.TryParse(iPart, out double i))
                                    {
                                        int eValID = (int)Math.Round(eValue);
                                        i *= 1000.0;
                                        series.Points.AddXY(eValID, i);
                                    }
                                }
                            }
                        }

                        // 添加系列到图表
                        ch折线图.Series.Add(series);

                        自动化CV测试平台.HumanUi.LocalNotice("图表数据已加载完成！", "打开成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    }
                    catch (Exception ex)
                    {
                        自动化CV测试平台.HumanUi.LocalNotice($"读取失败：{ex.Message}", "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    }
                }
            }
        }



        private void bt连接_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm分析仪.bt连接_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                //bool 连接设备状态 = await 分析仪控制类.连接设备();
                //if (!连接设备状态) { 自动化CV测试平台.HumanUi.LocalNotice("连接设备未成功"); return; }
                List<string> 号机 = await 分析仪控制类.获取号机();
                this.Invoke(new Action(() =>
                {
                    cmb号机列表.Items.Clear();

                    foreach (string 号 in 号机)
                    {
                        cmb号机列表.Items.Add(号);
                    }
                    cmb号机列表.Text = 号机[0].ToString();
                    Console.WriteLine("设备连接成功！");
                }));
            }, priority: 1);
        }

        private async void bt检测_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm分析仪.bt检测_Click")) return;
            if (cmb号机列表.Items.Count == 0)
            {
                自动化CV测试平台.HumanUi.LocalNotice("设备未连接成功");
                return;
            }

            ExperimentType experimentType = ExperimentType.Circle_Voltammetry_Multiple_Cycles_New_StepHeight;

            int 设备id = 0;
            switch (cmb号机列表.Text)
            {
                case "1号机":
                    设备id = 1;
                    break;
                case "2号机":
                    设备id = 2;
                    break;
                case "3号机":
                    设备id = 3;
                    break;
            }
            分析仪参数 分析仪参数 = new 分析仪参数();
            分析仪参数.是否使用初始电位 = true;
            分析仪参数.开始电位 = -1f;
            分析仪参数.开始电位的参考类型 = 0;

            分析仪参数.顶点电位1 = 1;
            分析仪参数.顶点电位1参考类型 = 0;

            分析仪参数.顶点电位2 = -2;
            分析仪参数.顶点电位2参考类型 = 0;

            分析仪参数.是否使用最终电位 = true;
            分析仪参数.最终电位 = -1f;
            分析仪参数.最终电位参考类型 = 0;

            分析仪参数.扫描速率 = 0.1f;
            分析仪参数.扫描圈数 = 1;

            分析仪参数.电压量程是否自动 = 1;
            分析仪参数.电压量程 = "1000";

            分析仪参数.电流量程是否自动 = 1;
            分析仪参数.电流量程 = "1000";

            分析仪参数.电流滤波是否自动 = 0;
            分析仪参数.电流滤波 = "10Hz";

            分析仪参数.电压滤波是否自动 = 0;
            分析仪参数.电压滤波 = "10Hz";

            分析仪参数.静置时间 = 5;

            分析仪参数.电位间隔 = 10;

            分析仪控制类.StartExperimentByThread(experimentType, 设备id, 分析仪参数);
            await System.Threading.Tasks.Task.Delay(3000);
            if (CVRemote.OperatorControl.StopLatched) return;

            Priorityqueue.添加_Task(async () =>
            {
                ch折线图.Series.Clear();

                Series series = new Series("I vs E");
                series.ChartType = SeriesChartType.Line;
                series.Color = GetRandomDistinctColor();
                series.BorderWidth = 2;
                ch折线图.Series.Add(series);

                bool hasReceivedData = false;
                double emptyDataDuration = 0;

                string 电流单位 = "μA";
                double 电流缩放因子 = 1000.0;
                string 电流格式 = "0.00";

                while (true)
                {
                    (float[] Time, float[] E, float[] I) = await 分析仪控制类.ShowExperimentDataAsync(设备id);

                    bool allEmpty = (Time == null || Time.Length == 0) &&
                                    (E == null || E.Length == 0) &&
                                    (I == null || I.Length == 0);

                    if (allEmpty)
                    {
                        if (hasReceivedData)
                        {
                            emptyDataDuration += 300;
                            Console.WriteLine($"数据为空，已接收过数据，累计空数据时长: {emptyDataDuration} ms");

                            if (emptyDataDuration >= 3000)
                            {
                                Console.WriteLine("接收过数据，之后连续 3 秒无数据，任务终止");
                                break;
                            }
                        }
                        else
                        {
                            Console.WriteLine("数据为空，尚未接收到有效数据，不计时");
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

                        Ivalue *= 电流缩放因子;

                        Console.WriteLine($"E: {Evalue}, I: {Ivalue}");

                        ch折线图.Invoke(new Action(() =>
                        {
                            ch折线图.Series["I vs E"].Points.AddXY(Evalue, Ivalue);
                        }));
                    }

                    await Task.Delay(300);
                }

                Console.WriteLine("实验任务已自动结束");
            }, priority: 1);
        }

    }
}


