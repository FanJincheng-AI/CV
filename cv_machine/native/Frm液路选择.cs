using System;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class Frm液路选择 : Form
    {
        public Frm液路选择()
        {
            InitializeComponent();
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Close();
        }

        private void bt_目标温度设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm液路选择.bt_目标温度设置_Click")) return;
            if (!Frm主界面.serialPort2.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
           ;
            decimal dspeed = 0;
            if (decimal.TryParse(te_目标温度.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("目标温度错误"); return; }
            int speed = (int)(dspeed * 100);

            Priorityqueue.添加_Task(async () =>
            {
                if (te_目标温度.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(speed >> 8);
                    data[1] = (byte)(speed);
                    byte[] comb = Modbus.Command06(1, 20, data);

                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    te_目标温度.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);

        }

        private void bt_目标转速设置_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm液路选择.bt_目标转速设置_Click")) return;
            if (!Frm主界面.serialPort2.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }
           ;
            decimal dspeed = 0;
            if (decimal.TryParse(tb_目标转速.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("目标转速错误"); return; }
            int speed = (int)(dspeed * 10);
            Priorityqueue.添加_Task(async () =>
            {

                if (tb_目标转速.Text.Length > 0)
                {
                    byte[] data = new byte[2];
                    data[0] = (byte)(speed >> 8);
                    data[1] = (byte)(speed);
                    byte[] comb = Modbus.Command06(1, 22, data);

                    await Task.Run(() => Frm主界面.COM1Comand(comb));
                    tb_目标转速.ForeColor = System.Drawing.Color.Black;
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("P值还未输入");
                }
            }, priority: 1);
        }

        private void ti_实时数据_Tick(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort2.IsOpen) { return; }
           ;
            Priorityqueue.添加_Task(async () =>
            {
                byte[] comd = Modbus.Command03(1, 21, 3);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                if (comd != null)
                {
                    int data = ((int)comd[3] * 256 + (int)comd[4]);
                    la_实际温度.Text = $"实时温度{data / 100}度";
                    data = ((int)comd[7] * 256 + (int)comd[8]);
                    la_电机状态.Text = $"电机正在{(data == 1 ? "运行" : "停止")}";
                }
            }, priority: 2);
        }
    }
}
