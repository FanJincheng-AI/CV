using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm金属浴 : Form
    {
        public Frm金属浴()
        {
            InitializeComponent();
        }

        private void bt_站号设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_站号设置_Click")) return;
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            if (tb站号.Text.Length > 0)
            {
                Priorityqueue.添加_Task(async () =>
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(int.Parse(tb站号.Text) >> 8);
                    data[1] = (byte)(int.Parse(tb站号.Text));
                    byte[] comb = Modbus.Command06(1, 1, data);

                    await Task.Run(() => Frm主界面.COM1Comand(comb));

                    tb站号.ForeColor = System.Drawing.Color.Black;
                }, priority: 1); ;

            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("站号未输入");
            }
        }
        private void bt_站号读取_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 1, 1);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    tb站号.Text = ((int)comd[3] * 256 + (int)comd[4]).ToString();
                    tb站号.ForeColor = System.Drawing.Color.Red;
                }
            }, priority: 1);

        }


        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Dispose();
        }

        private void bt_P值设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_P值设置_Click")) return;
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_P值.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(int.Parse(te_P值.Text) >> 8);
                    data[1] = (byte)(int.Parse(te_P值.Text));
                    byte[] comb = Modbus.Command06(1, 10, data);

                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    te_P值.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);

        }

        private void bt_P值读取_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 10, 2026);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    te_P值.Text = ((int)comd[3] * 256 + (int)comd[4]).ToString();
                    te_P值.ForeColor = System.Drawing.Color.Red;
                }
            }, priority: 1);

        }

        private void bt_I值设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_I值设置_Click")) return;
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_I值.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(int.Parse(te_I值.Text) >> 8);
                    data[1] = (byte)(int.Parse(te_I值.Text));
                    byte[] comb = Modbus.Command06(1, 11, data);


                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    te_I值.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);

        }

        private void bt_I值读取_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 11, 23);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    te_I值.Text = ((int)comd[3] * 256 + (int)comd[4]).ToString();
                    te_I值.ForeColor = System.Drawing.Color.Red;
                }
            }, priority: 1);
        }

        private void bt_D值设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_D值设置_Click")) return;
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_D值.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(int.Parse(te_D值.Text) >> 8);
                    data[1] = (byte)(int.Parse(te_D值.Text));
                    byte[] comb = Modbus.Command06(1, 12, data);
                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    te_D值.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);

        }

        private void bt_D值读取_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 12, 598);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    te_D值.Text = ((int)comd[3] * 256 + (int)comd[4]).ToString();
                    te_D值.ForeColor = System.Drawing.Color.Red;
                }
            }, priority: 1);

        }

        private void bu_温度校准值设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bu_温度校准值设置_Click")) return;
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                if (te_温度校准值.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(int.Parse(te_温度校准值.Text) >> 8);
                    data[1] = (byte)(int.Parse(te_温度校准值.Text));
                    byte[] comb = Modbus.Command06(1, 13, data);

                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    te_温度校准值.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);
        }

        private void bt_温度校准值读取_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
            ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 13, 0);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    te_温度校准值.Text = ((int)comd[3] * 256 + (int)comd[4]).ToString();
                    te_温度校准值.ForeColor = System.Drawing.Color.Red;
                }
            }, priority: 1);
        }

        private void bt_目标温度设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_目标温度设置_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                decimal dspeed = 0;
                if (decimal.TryParse(te_目标温度.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("目标温度错误"); return; }
                int speed = (int)(dspeed * 100);
                bool 设置温度状态 = await 金属域控制类.设置温度(speed);
                if (设置温度状态) { 自动化CV测试平台.HumanUi.LocalNotice("设置温度成功"); return; }
            }, priority: 1);

        }

        private void bt_目标转速设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt_目标转速设置_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                decimal dspeed = 0;
                if (decimal.TryParse(tb_目标转速.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("目标转速错误"); return; }
                int speed = (int)(dspeed);

                bool 设置转速状态 = await 金属域控制类.设置转速(speed);
                if (设置转速状态) { 自动化CV测试平台.HumanUi.LocalNotice("设置转速成功"); return; }
            }, priority: 1);
        }

        private void ti_实时数据_Tick(object sender, EventArgs e)
        {
            Priorityqueue.添加_Task(async () =>
            {
                Dictionary<string, int> 查询数据 = await 金属域控制类.获取状态();
                la_实际温度.Text = $"实时温度{查询数据["当前温度"] / 100}度";
                la_电机状态.Text = $"电机正在{(查询数据["运行状态"] == 1 ? "运行" : "停止")}";

            }, priority: 2);
        }
        private void te_目标温度_TextChanged(object sender, EventArgs e)
        {
            金属域.目标温度 = te_目标温度.Text;
        }

        private void tb_目标转速_TextChanged(object sender, EventArgs e)
        {
            金属域.目标转数 = tb_目标转速.Text;
        }

        private void tb_目标延时_TextChanged(object sender, EventArgs e)
        {
            金属域.目标延时 = tb_目标延时.Text;
        }

        private void bt保存_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt保存_Click")) return;
            if (string.IsNullOrWhiteSpace(金属域.目标温度) ||
                string.IsNullOrWhiteSpace(金属域.目标转数) ||
                string.IsNullOrWhiteSpace(金属域.目标延时))
            {
                自动化CV测试平台.HumanUi.LocalNotice("请先填写完整的目标温度、转数和延时。", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            var 保存对象 = new 金属域保存数据
            {
                目标温度 = 金属域.目标温度,
                目标转数 = 金属域.目标转数,
                目标延时 = 金属域.目标延时
            };

            var serializer = new JavaScriptSerializer();
            string json = serializer.Serialize(保存对象);

            string 文件路径 = Path.Combine(Application.StartupPath, "金属域配置.json");
            File.WriteAllText(文件路径, json);

            自动化CV测试平台.HumanUi.LocalNotice("保存成功！");
        }

        private void Frm金属浴_Load(object sender, EventArgs e)
        {
            string 文件路径 = Path.Combine(Application.StartupPath, "金属浴配置.json");

            if (!File.Exists(文件路径))
            {
                return;
            }

            try
            {
                string json = File.ReadAllText(文件路径);
                var serializer = new JavaScriptSerializer();
                金属域保存数据 金属浴配置数据 = serializer.Deserialize<金属域保存数据>(json);

                te_目标温度.Text = 金属浴配置数据.目标温度;
                tb_目标转速.Text = 金属浴配置数据.目标转数;
                tb_目标延时.Text = 金属浴配置数据.目标延时;

            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("读取配置失败：" + ex.Message, "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }

        }

        private void bt关闭_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm金属浴.bt关闭_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                bool 设置温度状态 = await 金属域控制类.设置温度(0);
                if (设置温度状态) { 自动化CV测试平台.HumanUi.LocalNotice("设置温度成功"); return; }

                bool 设置转速状态 = await 金属域控制类.设置转速(0);
                if (设置转速状态) { 自动化CV测试平台.HumanUi.LocalNotice("设置转速成功"); return; }
            }, priority: 1);
        }
    }
    public class 金属域
    {
        public static string 目标温度 { get; set; }
        public static string 目标转数 { get; set; }
        public static string 目标延时 { get; set; }
    }

    public class 金属域保存数据
    {
        public string 目标温度 { get; set; }
        public string 目标转数 { get; set; }
        public string 目标延时 { get; set; }
    }

}
