using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm三工位移液模组 : Form
    {
        public static String frm = "";  //三工位移液体模组地址
        public Frm三工位移液模组()
        {
            InitializeComponent();
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }
        private void bt_孔位_Click(object sender, System.EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt_孔位_Click")) return;
            if (!Frm主界面.serialPort2.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("串口未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_地址.Text.Length == 0 || tb_抽孔位.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
                ;
                string data = $"/{te_地址.Text}I{tb_抽孔位.Text}R ";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
            }, priority: 1);
        }
        private void bt_液量设置_Click(object sender, System.EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt_液量设置_Click")) return;
            if (!Frm主界面.serialPort2.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("串口未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_地址.Text.Length == 0 || tb_抽孔位.Text.Length == 0 || tb_液量.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
                ;
                string data = $"/{te_地址.Text}I{tb_抽孔位.Text}A{tb_液量.Text}R";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
            }, priority: 1);
        }
        private void bt_复位_Click(Object sender, System.EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt_复位_Click")) return;
            if (!Frm主界面.serialPort2.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("串口未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_地址.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
                ;
                string data = $"/{te_地址.Text}ZR";
                await Task.Run(() => Frm主界面.serialPort2.WriteLine(data));
            }, priority: 1);
        }
        private void ti_实时数据_Tick(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort2.IsOpen) { return; }
       ;
            Priorityqueue.添加_Task(async () =>
            {
                string data = $"/{te_地址.Text}Q";
                byte[] receivedData = await Task.Run(() => Frm主界面.COM2Comand(data));

                if (receivedData != null && receivedData.Length > 0)
                {
                    string hexStr = Encoding.ASCII.GetString(receivedData);
                    lb_当前状态.Text = $"当前状态:{hexStr}";
                }
                else
                {
                    return;
                }

            }, priority: 2);
        }
        private void te_地址_TextChanged(object sender, EventArgs e)
        {
            frm = te_地址.Text;
        }

        private void bt添加_Click(object sender, EventArgs e)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(tb_抽孔位.Text) || string.IsNullOrWhiteSpace(tb_液量.Text) || string.IsNullOrWhiteSpace(tb_排孔位.Text)
                    || string.IsNullOrWhiteSpace(tb旋转角度.Text) || string.IsNullOrWhiteSpace(tb升降步数.Text))
                {
                    自动化CV测试平台.HumanUi.LocalNotice("孔位号和液量不能为空！");
                    return;
                }

                if (!int.TryParse(tb_抽孔位.Text, out int 抽孔位号) || !int.TryParse(tb_排孔位.Text, out int 排孔位号))
                {
                    自动化CV测试平台.HumanUi.LocalNotice("孔位号必须是整数！");
                    return;
                }

                多工位设置界面 多工位 = new 多工位设置界面();
                多工位.设置(tb_抽孔位.Text, tb_液量.Text, tb_排孔位.Text, tb旋转角度.Text, tb升降步数.Text, cb是否移动.Checked);
                fp多工位运动列表.Controls.Add(多工位);

            }
            catch (Exception) { }
        }

        private void bt保存_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt保存_Click")) return;
            try
            {
                List<Dictionary<string, object>> 当前控件数据列表 = new List<Dictionary<string, object>>();

                foreach (Control control in fp多工位运动列表.Controls)
                {
                    if (control is 多工位设置界面 控件)
                    {
                        Dictionary<string, object> data = 控件.查询();

                        当前控件数据列表.Add(new Dictionary<string, object>(data));
                    }
                }

                if (当前控件数据列表.Count == 0)
                {
                    自动化CV测试平台.HumanUi.LocalNotice("没有获取到任何数据！");
                    return;
                }

                // 直接覆盖写入，不读取原文件
                string 文件路径 = Path.Combine(Application.StartupPath, "多工位加液配置数据.json");

                var serializer = new JavaScriptSerializer();
                string json = serializer.Serialize(当前控件数据列表);

                File.WriteAllText(文件路径, json, Encoding.UTF8);

                自动化CV测试平台.HumanUi.LocalNotice("保存成功！");
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("保存失败：" + ex.Message);
            }
        }

        private void Frm三工位移液模组_Load(object sender, EventArgs e)
        {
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

                foreach (var item in 配置列表)
                {
                    多工位设置界面 多工位 = new 多工位设置界面();
                    bool 是否移动 = false;
                    bool.TryParse(item["是否移动"]?.ToString(), out 是否移动);

                    多工位.设置(
                        item["抽孔位"]?.ToString(),
                        item["液量"]?.ToString(),
                        item["排孔位"]?.ToString(),
                        item["舵机角度"]?.ToString(),
                        item["电机升降"]?.ToString(),
                        是否移动
                    );
                    fp多工位运动列表.Controls.Add(多工位);
                }
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("加载配置失败：" + ex.Message);
            }

        }

        private void bt运行_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt运行_Click")) return;
            try
            {
                Priorityqueue.添加_Task(async () =>
                {
                    await _1_3工位加液.多复位("4");
                    foreach (Control control in fp多工位运动列表.Controls)
                    {
                        if (control is 多工位设置界面 控件)
                        {
                            Dictionary<string, object> data = 控件.查询();
                            bool 是否移动 = false;
                            bool.TryParse(data["是否移动"]?.ToString(), out 是否移动);
                            if (是否移动)
                            {
                                await _1_3工位加液.舵机升降(0);
                                await _1_3工位加液.多舵机旋转("3", int.Parse(data["舵机角度"].ToString()));
                                await Task.Delay(1000);
                                await _1_3工位加液.多舵机旋转("3", int.Parse(data["舵机角度"].ToString()));
                                await Task.Delay(1000);
                                await _1_3工位加液.舵机升降(int.Parse(data["电机升降"].ToString()));
                            }
                            bool 一号清理加液状态 = await _1_3工位加液.多液量设置("2", data["抽孔位"].ToString(), data["液量"].ToString(), data["排孔位"].ToString());
                            if (!一号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                            bool 二号清理加液状态 = await _1_3工位加液.多液量设置("3", data["抽孔位"].ToString(), data["液量"].ToString(), data["排孔位"].ToString());
                            if (!二号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                            bool 三号清理加液状态 = await _1_3工位加液.多液量设置("4", data["抽孔位"].ToString(), data["液量"].ToString(), data["排孔位"].ToString());
                            if (!三号清理加液状态) { 自动化CV测试平台.HumanUi.LocalNotice("加液状态失败！"); return; }
                        }
                    }
                    await _1_3工位加液.舵机升降(0);
                    await _1_3工位加液.多舵机旋转("3", 278);
                    await Task.Delay(1000);
                    await _1_3工位加液.多舵机旋转("3", 278);
                    await _1_3工位加液.舵机升降(97000);
                    await _1_3工位加液.抽液("2", "1", "0.5");
                    await _1_3工位加液.抽液("3", "1", "0.5");
                    await _1_3工位加液.抽液("4", "1", "0.5");

                    await _1_3工位加液.舵机升降(0);
                    await _1_3工位加液.多舵机旋转("3", 590);
                    await Task.Delay(1000);
                    await _1_3工位加液.多舵机旋转("3", 590);
                    await _1_3工位加液.舵机升降(76000);
                    await _1_3工位加液.排液("2", "1");
                    await _1_3工位加液.排液("3", "1");
                    await _1_3工位加液.排液("4", "1");



                    await _1_3工位加液.舵机升降(0);
                    await _1_3工位加液.多舵机旋转("3", 278);
                    await Task.Delay(1000);
                    await _1_3工位加液.多舵机旋转("3", 278);
                    await _1_3工位加液.舵机升降(97000);
                    string 一号 = Setting.ReadItem("一号抽液泵");
                    string 二号 = Setting.ReadItem("二号抽液泵");
                    string 三号 = Setting.ReadItem("三号抽液泵");
                    await _1_3工位加液.多液量设置("2", "1", $"{一号}", "6");
                    await _1_3工位加液.多液量设置("3", "1", $"{二号}", "6");
                    await _1_3工位加液.多液量设置("4", "1", $"{三号}", "6");

                    await _1_3工位加液.舵机升降(0);
                    await _1_3工位加液.多舵机旋转("3", 1100);
                    await Task.Delay(1000);
                    await _1_3工位加液.多舵机旋转("3", 1100);
                    自动化CV测试平台.HumanUi.LocalNotice("多工位运行完成");

                }, priority: 1);
            }
            catch (Exception) { }
        }

        private void bt升降_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt升降_Click")) return;
            try
            {
                Priorityqueue.添加_Task(async () =>
                {
                    bool 升降状态 = await _1_3工位加液.舵机升降(int.Parse(tb升降步数.Text));
                    if (升降状态) { 自动化CV测试平台.HumanUi.LocalNotice("电机升降完成"); return; }
                }, priority: 1);

            }
            catch (Exception) { }
        }

        private void bt旋转_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt旋转_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                bool 舵机旋转状态 = await _1_3工位加液.多舵机旋转("3", int.Parse(tb旋转角度.Text));
                if (舵机旋转状态) { 自动化CV测试平台.HumanUi.LocalNotice("舵机旋转完成"); return; }
            }, priority: 1);

        }

        private void bt复位_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm三工位移液模组.bt复位_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                bool 升降状态 = await _1_3工位加液.舵机升降(-64000, 300, 1000, 250, 50);
                if (!升降状态) { 自动化CV测试平台.HumanUi.LocalNotice("电机复位正常未到位"); return; }
                bool 复位状态 = await _1_3工位加液.置于0点();
                if (复位状态) { 自动化CV测试平台.HumanUi.LocalNotice("电机复位成功"); return; }

            }, priority: 1);
        }

        private void bt抽液设置_Click(object sender, EventArgs e)
        {
            三工位抽液设置 设置 = new 三工位抽液设置();
            设置.ShowDialog();
        }

        private void bt舵机与升降配置_Click(object sender, EventArgs e)
        {
            三工位舵机与升降配置 配置 = new 三工位舵机与升降配置();
            配置.ShowDialog();
        }
    }
}
