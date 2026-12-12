using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Windows.Forms.VisualStyles;

namespace 自动化CV测试平台
{
    public partial class 批量处理队列 : Form
    {
        private 样粉瓶点位控制类 样品瓶点位控制类 = new 样粉瓶点位控制类();
        List<KeyValuePair<string, Dictionary<string, string>>> dictionaryList = new List<KeyValuePair<string, Dictionary<string, string>>>();
        private Frm主界面 frm;

        [DllImport("user32.dll")]
        public static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        public static extern int SendMessage(IntPtr hWnd, int Msg, int wParam, int lParam);

        const int WM_NCLBUTTONDOWN = 0xA1;
        const int HT_CAPTION = 0x2;

        public 批量处理队列(Frm主界面 frm)
        {
            InitializeComponent();
            this.frm = frm;
        }

        private void bt添加样品_Click(object sender, EventArgs e)
        {
            string 文件路径 = Path.Combine(Application.StartupPath, "金属域配置.json");

            if (!File.Exists(文件路径))
            {
                自动化CV测试平台.HumanUi.LocalNotice("金属浴配置文件不存在，请先去设置金属浴", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            List<(int row, int col, string groupName)> 样品瓶左侧可以使用点位 = 样品瓶点位控制类.FindAllBy状态(样粉瓶点位控制类.点位组.左组, 样粉瓶点位控制类.点位状态.未处理);
            List<(int row, int col, string groupName)> 样品瓶右侧可以使用点位 = 样品瓶点位控制类.FindAllBy状态(样粉瓶点位控制类.点位组.右组, 样粉瓶点位控制类.点位状态.未处理);
            Frm样粉瓶 frm = new Frm样粉瓶(样品瓶左侧可以使用点位, 样品瓶右侧可以使用点位);
            frm.ShowDialog();
        }

        private void 绑定队列数据_Tick(object sender, EventArgs e)
        {
            dictionaryList = Frm主界面.dictionary.ToList();

            if (Frm主界面.dictionary.Count == 0) { return; }

            dg队列.Rows.Clear();
            int i = 1;

            dg队列.Rows.Clear();

            foreach (var 样品瓶数据 in Frm主界面.dictionary)
            {
                var 样品瓶编号 = 样品瓶数据.Key;
                var 样品瓶内部数据 = 样品瓶数据.Value;
                int 固体加样仪质量数据 = 0;
                double 液体体积 = 0;
                string 粉桶位置 = "";
                if (样品瓶内部数据 != null && 样品瓶内部数据.Count > 0)
                {
                    foreach (var 其他数据 in 样品瓶内部数据)
                    {
                        粉桶位置 = 其他数据.Key;
                        var 固体加样仪数据 = 其他数据.Value;

                        string[] parts = 固体加样仪数据.Split(',');
                        固体加样仪质量数据 += int.Parse(parts[0].Split(':')[1].Trim());

                        if (Frm主界面.单工位参数.TryGetValue(样品瓶编号, out var 配置列表))
                        {
                            foreach (var 配置 in 配置列表)
                            {
                                液体体积 += 配置.加液量;
                            }
                        }
                    }
                    dg队列.Rows.Add(
                               i,
                               样品瓶编号,
                               粉桶位置,
                               固体加样仪质量数据,
                               液体体积
                               );
                    i++;
                }
            }
        }
        private void dg队列_CellPainting(object sender, DataGridViewCellPaintingEventArgs e)
        {
            if (e.ColumnIndex >= 0 && e.RowIndex >= 0 && dg队列.Columns[e.ColumnIndex].Name == "移动")
            {
                e.PaintBackground(e.ClipBounds, true);
                e.PaintContent(e.ClipBounds);

                int buttonWidth = e.CellBounds.Width / 2;
                int buttonHeight = e.CellBounds.Height;

                Rectangle upRect = new Rectangle(e.CellBounds.X, e.CellBounds.Y, buttonWidth, buttonHeight);
                Rectangle downRect = new Rectangle(e.CellBounds.X + buttonWidth, e.CellBounds.Y, buttonWidth, buttonHeight);

                ButtonRenderer.DrawButton(e.Graphics, upRect, "↑", dg队列.Font, false, PushButtonState.Normal);
                ButtonRenderer.DrawButton(e.Graphics, downRect, "↓", dg队列.Font, false, PushButtonState.Normal);

                e.Handled = true;
            }
        }

        private void bt保存_Click(object sender, EventArgs e)
        {
            using (SaveFileDialog saveDialog = new SaveFileDialog())
            {
                saveDialog.Title = "保存样品数据";
                saveDialog.Filter = "JSON 文件 (*.json)|*.json";
                saveDialog.FileName = "批处理队列数据.json";

                if (saveDialog.ShowDialog() == DialogResult.OK)
                {
                    string 保存路径 = saveDialog.FileName;

                    try
                    {
                        保存字典(保存路径);
                        自动化CV测试平台.HumanUi.LocalNotice("保存成功: " + 保存路径, "成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    }
                    catch (Exception ex)
                    {
                        自动化CV测试平台.HumanUi.LocalNotice("保存失败: " + ex.Message, "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    }
                }
            }
        }


        public static void 保存字典(string 文件路径)
        {
            var serializer = new JavaScriptSerializer();

            string 金属配置路径 = Path.Combine(Application.StartupPath, "金属域配置.json");
            金属配置数据 金属配置 = null;

            if (File.Exists(金属配置路径))
            {
                try
                {
                    string json配置 = File.ReadAllText(金属配置路径);
                    金属配置 = serializer.Deserialize<金属配置数据>(json配置);
                }
                catch (Exception ex)
                {
                    自动化CV测试平台.HumanUi.LocalNotice("读取金属浴配置失败：" + ex.Message, "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("金属浴配置文件不存在，请先去设置金属浴。", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            var 数据 = new 保存数据结构
            {
                空瓶字典 = Frm主界面.dictionary,
                分析仪参数 = Frm主界面.分析仪参数设置,
                金属浴参数 = 金属配置,
                单工位参数 = Frm主界面.单工位参数
            };

            string json = serializer.Serialize(数据);
            File.WriteAllText(文件路径, json);

            自动化CV测试平台.HumanUi.LocalNotice("保存成功！", "提示", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }



        private void bt导入队列_Click(object sender, EventArgs e)
        {
            using (OpenFileDialog openFileDialog = new OpenFileDialog())
            {
                openFileDialog.Filter = "JSON文件|*.json";
                openFileDialog.Title = "选择样品数据文件";

                if (openFileDialog.ShowDialog() == DialogResult.OK)
                {
                    string 文件路径 = openFileDialog.FileName;
                    读取字典(文件路径);
                    自动化CV测试平台.HumanUi.LocalNotice("读取成功");
                }
            }
        }

        public static void 读取字典(string 文件路径)
        {
            try
            {
                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();

                var 数据 = serializer.Deserialize<保存数据结构>(json);

                Frm主界面.dictionary = 数据.空瓶字典 ?? new Dictionary<string, Dictionary<string, string>>();
                Frm主界面.分析仪参数设置 = 数据.分析仪参数 ?? new Dictionary<string, 分析仪参数>();

                if (数据.金属浴参数 != null)
                {
                    金属域.目标温度 = 数据.金属浴参数.目标温度;
                    金属域.目标转数 = 数据.金属浴参数.目标转数;
                    金属域.目标延时 = 数据.金属浴参数.目标延时;
                }

                Frm主界面.单工位参数 = 数据.单工位参数 ?? new Dictionary<string, List<单工位数据>>();
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("读取失败: " + ex.Message);

                Frm主界面.dictionary = new Dictionary<string, Dictionary<string, string>>();
                Frm主界面.分析仪参数设置 = new Dictionary<string, 分析仪参数>();
                Frm主界面.单工位参数 = new Dictionary<string, List<单工位数据>>();
            }
        }


        private void bt开始测试_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("批量处理队列.bt开始测试_Click")) return;
            frm.ps_称重舱门打开_method();
        }

        private void dg队列_CellMouseClick(object sender, DataGridViewCellMouseEventArgs e)
        {
            if (e.RowIndex >= 0 && dg队列.Columns[e.ColumnIndex].Name == "移动")
            {
                int buttonWidth = dg队列[e.ColumnIndex, e.RowIndex].Size.Width / 2;
                int relativeX = e.Location.X;

                string 当前空瓶位置数据 = dg队列.Rows[e.RowIndex].Cells["空瓶位置"].Value.ToString();

                if (relativeX < buttonWidth)
                {
                    Console.WriteLine("点击了↑");

                    if (e.RowIndex > 0)
                    {
                        string 上一个空瓶位置数据 = dg队列.Rows[e.RowIndex - 1].Cells["空瓶位置"].Value.ToString();

                        int index1 = dictionaryList.FindIndex(kv => kv.Key == 当前空瓶位置数据);
                        int index2 = dictionaryList.FindIndex(kv => kv.Key == 上一个空瓶位置数据);

                        if (index1 >= 0 && index2 >= 0)
                        {
                            var temp = dictionaryList[index1];
                            dictionaryList[index1] = dictionaryList[index2];
                            dictionaryList[index2] = temp;

                            Frm主界面.dictionary.Clear();
                            foreach (var kv in dictionaryList)
                            {
                                Frm主界面.dictionary[kv.Key] = kv.Value;
                            }
                        }
                    }
                }
                else
                {
                    Console.WriteLine("点击了↓");
                    if (e.RowIndex < dg队列.Rows.Count)
                    {
                        string 下一个空瓶位置数据 = dg队列.Rows[e.RowIndex + 1].Cells["空瓶位置"].Value.ToString();

                        int index1 = dictionaryList.FindIndex(kv => kv.Key == 当前空瓶位置数据);
                        int index2 = dictionaryList.FindIndex(kv => kv.Key == 下一个空瓶位置数据);

                        if (index1 >= 0 && index2 >= 0)
                        {
                            var temp = dictionaryList[index1];
                            dictionaryList[index1] = dictionaryList[index2];
                            dictionaryList[index2] = temp;

                            Frm主界面.dictionary.Clear();
                            foreach (var kv in dictionaryList)
                            {
                                Frm主界面.dictionary[kv.Key] = kv.Value;
                            }
                        }
                    }
                }
            }
            else if (e.RowIndex >= 0 && dg队列.Columns[e.ColumnIndex].Name == "操作")
            {
                string 当前空瓶位置数据 = dg队列.Rows[e.RowIndex].Cells["空瓶位置"].Value.ToString();

                int index = dictionaryList.FindIndex(kv => kv.Key == 当前空瓶位置数据);
                if (index >= 0)
                {
                    dictionaryList.RemoveAt(index);

                    Frm主界面.dictionary.Clear();
                    foreach (var kv in dictionaryList)
                    {
                        Frm主界面.dictionary[kv.Key] = kv.Value;
                    }
                }

            }
        }
        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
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
    public class 保存数据结构
    {
        public Dictionary<string, Dictionary<string, string>> 空瓶字典 { get; set; }
        public Dictionary<string, 分析仪参数> 分析仪参数 { get; set; }
        public 金属配置数据 金属浴参数 { get; set; }
        public Dictionary<string, List<单工位数据>> 单工位参数 { get; set; }
    }
    public class 金属配置数据
    {
        public string 目标温度 { get; set; }
        public string 目标转数 { get; set; }
        public string 目标延时 { get; set; }
    }
}

