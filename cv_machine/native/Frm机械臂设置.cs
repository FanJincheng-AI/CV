using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm机械臂设置 : Form
    {
        private string 当前编号 = null;
        public FlowLayoutPanel 点位容器 => this.fp点位;

        public Frm机械臂设置(string data)
        {
            InitializeComponent();
            this.当前编号 = data;
            //机械臂连接();
        }

        private async Task 机械臂连接()
        {
            bool 连接状态 = await 机械臂控制类.机械臂连接_TCP();
            if (!连接状态) { 自动化CV测试平台.HumanUi.LocalNotice("机械臂连接失败!"); return; }
        }
        private void bt查询_Click(object sender, EventArgs e)
        {
            Priorityqueue.添加_Task(async () =>
            {
                int[] 点位 = await 机械臂控制类.机械臂点位查询();
                if (点位 == null) { 自动化CV测试平台.HumanUi.LocalNotice("查询点位失败"); return; }
                te_中关节1.Text = (点位[0]).ToString();
                te_中关节2.Text = (点位[1]).ToString();
                te_中关节3.Text = (点位[2]).ToString();
                te_中关节4.Text = (点位[3]).ToString();
                te_中关节5.Text = (点位[4]).ToString();
                te_中关节6.Text = (点位[5]).ToString();
            }, priority: 1);
        }

        private void btn运行_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.btn运行_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                // 261126-codex修改：人工点位示教不要求机械臂起点匹配已知安全点，但必须先让滑台闭环到位；成功前禁止机械臂/夹爪动作。
                decimal dspeed = 0;
                if (decimal.TryParse(tb_滑台圈数.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("设置位置错误"); return; }
                int speed = (int)(dspeed);

                if (decimal.TryParse(tb脉冲.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("设置位置错误"); return; }
                int 圈内脉冲 = (int)(dspeed);

                bool 滑台完成状态 = await 滑台.设置位置(speed, 圈内脉冲, false);
                if (!滑台完成状态)
                {
                    自动化CV测试平台.HumanUi.LocalNotice("滑台未正确到位，已禁止机械臂运行！");
                    Priorityqueue.暂停("点位调试时滑台未正确到位");
                    return;
                }

                // 261126-codex修改：只有滑台闭环到位后才允许配置夹爪并执行机械臂路径。
                bool 夹爪松开状态 = await 机械臂控制类.夹爪松开(int.Parse(tb夹爪.Text));
                if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); Priorityqueue.暂停("点位调试时夹爪松开失败"); return; }
                ////写入圈数
                //byte[] data = new byte[2];
                //data[0] = (byte)(speed >> 8);
                //data[1] = (byte)(speed);
                //byte[] comd = Modbus.Command06(1, 0x0205, data);
                //Frm主界面.COM1Comand(comd);

                ////移动前置于0
                //byte[] bytes = new byte[] { 0x00, 0x00 };
                //byte[] cmob = Modbus.Command06(1, 0x011F, bytes);
                //Frm主界面.COM1Comand(cmob);
                //data[0] = 0x00;
                //data[1] = 0x30;
                ////开始移动
                //byte[] comb = Modbus.Command06(1, 0x011F, data);
                //Frm主界面.COM1Comand(comb);
                //Thread.Sleep(1000);
                //while (true)
                //{
                //    byte[] cod = Modbus.Command03(1, 0x1000, 1);
                //    cod = Frm主界面.COM1Comand(cod);
                //    if (cod != null)
                //    {
                //        int da = ((int)cod[3] * 256 + (int)cod[4]);
                //        Console.WriteLine($"当前速度{da}");
                //        if (da == 0)
                //        {
                //            break;
                //        }
                //    }
                //}
                List<Dictionary<string, int>> 所有点位数据 = new List<Dictionary<string, int>>();
                //机械臂
                foreach (Control control in fp点位.Controls)
                {
                    if (control is 角度设置 设置控件)
                    {
                        Dictionary<string, int> list = 设置控件.GetData();
                        所有点位数据.Add(list);
                    }
                }
                bool 运行状态 = await 机械臂控制类.机械臂运行(所有点位数据);
                if (!运行状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------机械臂运动失败!"); return; }
                //夹爪
                bool 夹爪夹住状态 = await 机械臂控制类.夹爪夹住();
                if (!夹爪夹住状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪夹住失败!"); return; }
            }, priority: 1);
        }
        private void bt_回零_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.bt_回零_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                List<Dictionary<string, int>> 所有点位数据 = new List<Dictionary<string, int>>();
                for (int i = fp点位.Controls.Count - 1; i >= 0; i--)
                {
                    int trajectory_connect = (i == fp点位.Controls.Count - 1) ? 1 : 0;
                    if (fp点位.Controls[i] is 角度设置 设置控件)
                    {
                        Dictionary<string, int> list = 设置控件.GetData();
                        所有点位数据.Add(list);
                    }
                }
                bool 运行状态 = await 机械臂控制类.机械臂运行(所有点位数据);
                await Task.Run(() =>
                {
                    while (true)
                    {
                        if (运行状态)
                        {
                            Console.WriteLine("机械臂运行完成");
                            break;
                        }
                    }
                });
            }, priority: 1);

        }

        private void 夹爪_夹住(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.夹爪_夹住")) return;
            try
            {
                Priorityqueue.添加_Task(async () =>
                {
                    bool 夹爪夹住状态 = await 机械臂控制类.夹爪夹住(int.Parse(tb夹爪.Text));
                    if (!夹爪夹住状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪夹住失败!"); return; }

                }, priority: 1);
            }
            catch (Exception) { }
        }
        private void bt松开_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.bt松开_Click")) return;
            try
            {
                Priorityqueue.添加_Task(async () =>
                {
                    bool 夹爪松开状态 = await 机械臂控制类.夹爪松开();
                    if (!夹爪松开状态) { 自动化CV测试平台.HumanUi.LocalNotice("自动---------------夹爪松开失败!"); return; }
                }, priority: 1);
            }
            catch (Exception) { }
        }

        private void bt_保存_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.bt_保存_Click")) return;
            try
            {
                List<Dictionary<string, int>> 当前控件数据列表 = new List<Dictionary<string, int>>();

                foreach (Control control in fp点位.Controls)
                {
                    if (control is 角度设置 设置控件)
                    {
                        Dictionary<string, int> data = 设置控件.GetData();
                        data["类型"] = 设置控件.Get类型();
                        当前控件数据列表.Add(new Dictionary<string, int>(data));
                    }
                }

                if (当前控件数据列表.Count == 0)
                {
                    自动化CV测试平台.HumanUi.LocalNotice("未找到任何点位数据");
                    return;
                }

                Dictionary<string, object> 当前数据块 = new Dictionary<string, object>
                {
                    { "编号", 当前编号 },
                    { "点位", 当前控件数据列表 },
                    { "滑台",tb_滑台圈数.Text},
                    { "圈内脉冲", tb脉冲.Text},
                    { "夹爪",tb夹爪.Text }

                };

                // 文件路径
                string 文件路径 = Path.Combine(Application.StartupPath, "点位数据.json");

                // 定义数据结构：List<Dictionary<string, object>>，每个项 = 一组编号+点位
                List<Dictionary<string, object>> 所有点位数据 = new List<Dictionary<string, object>>();

                if (File.Exists(文件路径))
                {
                    try
                    {
                        string json = File.ReadAllText(文件路径);
                        var serializer = new JavaScriptSerializer();
                        所有点位数据 = serializer.Deserialize<List<Dictionary<string, object>>>(json) ?? new List<Dictionary<string, object>>();
                    }
                    catch
                    {
                        所有点位数据 = new List<Dictionary<string, object>>();
                        自动化CV测试平台.HumanUi.LocalNotice("点位数据文件格式不正确，已忽略原有数据");
                    }
                }

                // 判断是否已有此编号，进行更新
                bool 已更新 = false;
                for (int i = 0; i < 所有点位数据.Count; i++)
                {
                    if (所有点位数据[i].ContainsKey("编号") && 所有点位数据[i]["编号"]?.ToString() == 当前编号)
                    {
                        所有点位数据[i] = 当前数据块;
                        已更新 = true;
                        break;
                    }
                }

                if (!已更新)
                {
                    所有点位数据.Add(当前数据块);
                }

                // 保存 JSON
                var 保存器 = new JavaScriptSerializer();
                string 新json = 保存器.Serialize(所有点位数据);
                File.WriteAllText(文件路径, 新json);

                自动化CV测试平台.HumanUi.LocalNotice("全部点位数据已保存/更新");
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("保存失败：" + ex.Message);
            }
        }



        public 点位数据 ParseToolData(string json)
        {
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<点位数据>(json);
        }
        public 运动状态 YdZt(string json)
        {
            Console.WriteLine($"返回数据{json}");
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Deserialize<运动状态>(json);
        }
        public class ArmState
        {
            public List<int> err { get; set; }
            public List<int> joint { get; set; }
            public List<int> pose { get; set; }
        }

        public class 点位数据
        {
            public string state { get; set; }
            public ArmState arm_state { get; set; }
        }

        public class 运动状态
        {
            public string command { get; set; }
            public bool receive_state { get; set; }
            public string state { get; set; }
            public bool trajectory_state { get; set; }
            public int device { get; set; }
            public int trajectory_connect { get; set; }
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Close();
        }

        private void Frm机械臂设置_Load(object sender, EventArgs e)
        {
            try
            {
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
                    .FirstOrDefault(d => d.ContainsKey("编号") && d["编号"].ToString() == 当前编号);

                if (当前数据块 == null || !当前数据块.ContainsKey("点位"))
                    return;

                if (当前数据块.ContainsKey("滑台"))
                {
                    tb_滑台圈数.Text = 当前数据块["滑台"].ToString();
                }
                if (当前数据块.ContainsKey("圈内脉冲"))
                {
                    tb脉冲.Text = 当前数据块["圈内脉冲"].ToString();
                }
                if (当前数据块.ContainsKey("夹爪"))
                {
                    tb夹爪.Text = 当前数据块["夹爪"].ToString();
                }

                var 点位列表 = 当前数据块["点位"] as ArrayList;
                if (点位列表 == null)
                    return;

                fp点位.Controls.Clear();

                foreach (var 点位项 in 点位列表)
                {
                    var 数据字典 = 点位项 as Dictionary<string, object>;
                    if (数据字典 == null)
                        continue;

                    string 类型 = "中间";
                    if (数据字典.ContainsKey("类型"))
                    {
                        int 类型值;
                        if (int.TryParse(数据字典["类型"].ToString(), out 类型值))
                        {
                            类型 = 类型值 == 1 ? "中间" : "终止";
                        }
                    }

                    string 关节1 = 数据字典.ContainsKey("关节1") ? 数据字典["关节1"].ToString() : "0";
                    string 关节2 = 数据字典.ContainsKey("关节2") ? 数据字典["关节2"].ToString() : "0";
                    string 关节3 = 数据字典.ContainsKey("关节3") ? 数据字典["关节3"].ToString() : "0";
                    string 关节4 = 数据字典.ContainsKey("关节4") ? 数据字典["关节4"].ToString() : "0";
                    string 关节5 = 数据字典.ContainsKey("关节5") ? 数据字典["关节5"].ToString() : "0";
                    string 关节6 = 数据字典.ContainsKey("关节6") ? 数据字典["关节6"].ToString() : "0";


                    // 创建控件
                    角度设置 设置控件 = new 角度设置();
                    设置控件.setdata(类型, 关节1, 关节2, 关节3, 关节4, 关节5, 关节6);

                    // 添加控件到界面
                    fp点位.Controls.Add(设置控件);
                }
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("加载失败：" + ex.Message);
            }
        }

        private void bt添加_Click(object sender, EventArgs e)
        {
            角度设置 设置 = new 角度设置();
            设置.setdata(cb_选择.Text, te_中关节1.Text, te_中关节2.Text, te_中关节3.Text, te_中关节4.Text, te_中关节5.Text, te_中关节6.Text);
            fp点位.Controls.Add(设置);
        }

        private void bt配置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm机械臂设置.bt配置_Click")) return;
            try
            {
                Priorityqueue.添加_Task(async () =>
                {
                    // 261126-codex修改：人工配置也显示真实的寄存器通信自检结果。
                    bool 配置成功 = await 机械臂控制类.机械臂串口配置();
                    自动化CV测试平台.HumanUi.LocalNotice(配置成功 ? "夹爪串口配置及通信自检成功" : "夹爪串口配置失败");
                }, priority: 1);
            }
            catch (Exception) { }
        }

    }
}
