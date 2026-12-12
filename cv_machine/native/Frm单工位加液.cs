using System;
using System.Collections.Generic;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm单工位加液 : Form
    {
        public static string frm = "";//单工位地址
        private string 文件编号 = "";
        public Frm单工位加液(string 编号)
        {
            InitializeComponent();
            文件编号 = 编号;
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            Frm样粉瓶.标志返回();
            this.Dispose();
        }

        private void bt_孔位_Click(object sender, System.EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt_孔位_Click")) return;
            if (te_地址.Text.Length == 0 || tb_孔位.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
            Priorityqueue.添加_Task(async () =>
            {
                await _1_3工位加液.孔位(te_地址.Text, tb_孔位.Text);
            }, priority: 1);
        }

        private void bt_液量设置_Click(object sender, System.EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt_液量设置_Click")) return;
            if (te_地址.Text.Length == 0 || tb_孔位.Text.Length == 0 || tb_排液量.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
            Priorityqueue.添加_Task(async () =>
            {
                await _1_3工位加液.单液量设置(te_地址.Text, tb_孔位.Text, tb_排液量.Text);
            }, priority: 1);
        }
        public void bt_复位_Click(Object sender, EventArgs e)
        {
            if (te_地址.Text.Length == 0) { 自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！"); return; }
            Priorityqueue.添加_Task(async () =>
            {
                await _1_3工位加液.复位(te_地址.Text);
            }, priority: 1);
        }
        private void ti_实时数据_Tick(object sender, EventArgs e)
        {
            //Priorityqueue.添加_Task(async () =>
            //{
            //    string 完成状态 = await _1_3工位加液.获取状态(te_地址.Text);
            //    lb_当前状态.Text = $"当前状态:{完成状态}";
            //}, priority: 2);
        }
        private void te_地址_TextChanged(object sender, EventArgs e)
        {
            frm = te_地址.Text;
        }

        private void bt_旋转_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt_旋转_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                bool 舵机旋转状态 = await _1_3工位加液.单舵机旋转(te_地址.Text, int.Parse(tb_舵机旋转角度.Text));
                if (舵机旋转状态) { 自动化CV测试平台.HumanUi.LocalNotice("舵机旋转成功"); return; }

            }, priority: 1);
        }

        private void bt添加_Click(object sender, EventArgs e)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(tb_孔位.Text) || string.IsNullOrWhiteSpace(tb_排液量.Text) || string.IsNullOrWhiteSpace(tb_加液量.Text))
                {
                    自动化CV测试平台.HumanUi.LocalNotice("孔位号和液量不能为空！");
                    return;
                }

                if (!int.TryParse(tb_孔位.Text, out int 孔位号))
                {
                    自动化CV测试平台.HumanUi.LocalNotice("孔位号必须是整数！");
                    return;
                }

                // 检查是否已有相同孔位号的控件
                foreach (Control control in fp_孔位列表.Controls)
                {
                    if (control is 单多工位加液设置界面 控件)
                    {
                        if (控件.Tag != null && int.TryParse(控件.Tag.ToString(), out int 已有孔位号))
                        {
                            if (已有孔位号 == 孔位号)
                            {
                                自动化CV测试平台.HumanUi.LocalNotice($"已存在孔位 {孔位号}，不能重复添加！");
                                return;
                            }
                        }
                    }
                }

                单多工位加液设置界面 设置 = new 单多工位加液设置界面();
                设置.设置(tb_孔位.Text, tb_排液量.Text, tb_加液量.Text);
                设置.Tag = 孔位号;
                fp_孔位列表.Controls.Add(设置);
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("添加失败：" + ex.Message);
            }
        }


        private void bt保存_Click(object sender, EventArgs e)
        {
            try
            {
                if (!Frm主界面.单工位参数.ContainsKey(文件编号))
                {
                    Frm主界面.单工位参数[文件编号] = new List<单工位数据>();
                }

                List<Dictionary<string, int>> 当前控件数据列表 = new List<Dictionary<string, int>>();

                foreach (Control control in fp_孔位列表.Controls)
                {
                    if (control is 单多工位加液设置界面 控件)
                    {
                        Dictionary<string, int> data = 控件.查询();

                        if (!data.ContainsKey("孔位"))
                        {
                            自动化CV测试平台.HumanUi.LocalNotice("控件返回数据缺少唯一标识字段“孔位”！");
                            return;
                        }

                        // 构造单工位数据
                        var 单工位 = new 单工位数据
                        {
                            孔位 = data["孔位"],
                            排液量 = data.ContainsKey("排液量") ? data["排液量"] : 0,
                            加液量 = data.ContainsKey("加液量") ? data["加液量"] : 0
                        };

                        Frm主界面.单工位参数[文件编号].Add(单工位);

                        当前控件数据列表.Add(new Dictionary<string, int>(data));
                    }
                }

                if (当前控件数据列表.Count == 0)
                {
                    自动化CV测试平台.HumanUi.LocalNotice("未找到任何加液数据");
                    return;
                }

                this.Dispose();
                分析仪参数设置 分析仪参数设置 = new 分析仪参数设置(文件编号);
                分析仪参数设置.ShowDialog();

                自动化CV测试平台.HumanUi.LocalNotice("加液数据已保存（旧数据已清除）！");
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("保存失败：" + ex.Message);
            }
        }



        private void Frm单工位加液_Load(object sender, EventArgs e)
        {
            string 文件路径 = Path.Combine(Application.StartupPath, "加液配置数据.json");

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
                    单多工位加液设置界面 设置 = new 单多工位加液设置界面();
                    设置.设置(item["孔位"].ToString(), item["排液量"].ToString(), item["加液量"].ToString());
                    fp_孔位列表.Controls.Add(设置);
                }

                string 溶剂区 = Setting.ReadItem("溶剂区");
                string 废液区 = Setting.ReadItem("废液区");
                tb液体区.Text = 溶剂区;
                tb废液区.Text = 废液区;
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("加载配置失败：" + ex.Message);
            }
        }

        private void bt运行_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt运行_Click")) return;
            try
            {

                Priorityqueue.添加_Task(async () =>
                {
                    string 文件路径 = Path.Combine(Application.StartupPath, "加液配置数据.json");

                    if (!File.Exists(文件路径))
                        return;

                    try
                    {
                        string 溶剂区 = Setting.ReadItem("溶剂区");
                        string 废液区 = Setting.ReadItem("废液区");
                        string json = File.ReadAllText(文件路径);
                        var serializer = new JavaScriptSerializer();
                        List<Dictionary<string, object>> 配置列表 = serializer.Deserialize<List<Dictionary<string, object>>>(json);

                        if (配置列表 == null || 配置列表.Count == 0)
                            return;
                        await _1_3工位加液.复位("1");
                        foreach (var item in 配置列表)
                        {
                            await _1_3工位加液.单舵机旋转("3", int.Parse(废液区));
                            await _1_3工位加液.单液量设置("1", item["孔位"].ToString(), item["排液量"].ToString());
                            await _1_3工位加液.单舵机旋转("3", int.Parse(溶剂区));
                            await _1_3工位加液.单液量设置("1", item["孔位"].ToString(), item["加液量"].ToString());
                        }
                    }
                    catch (Exception ex)
                    {
                        自动化CV测试平台.HumanUi.LocalNotice("加载配置失败：" + ex.Message);
                    }
                }, priority: 1);
            }
            catch (Exception) { }
        }

        private void bt液体区_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt液体区_Click")) return;
            Setting.WriteItem("溶剂区", tb液体区.Text);
        }

        private void bt废液区_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm单工位加液.bt废液区_Click")) return;
            Setting.WriteItem("废液区", tb废液区.Text);
        }

        public void 返回按钮隐藏()
        {
            label8.Visible = false;
            tb液体区.Visible = false;
            bt液体区.Visible = false;

            label7.Visible = false;
            tb废液区.Visible = false;
            bt废液区.Visible = false;

            label2.Visible = false;
            tb_舵机旋转角度.Visible = false;
            bt液体区.Visible = false;


        }

    }
}
