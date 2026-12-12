using System;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm滑台 : Form
    {
        public Frm滑台()
        {
            InitializeComponent();
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Dispose();
        }

        private void bt_设备位置1_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm滑台.bt_设备位置1_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                decimal dspeed = 0;
                if (decimal.TryParse(te_圈数.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("设置位置错误"); return; }
                int speed = (int)(dspeed);

                if (decimal.TryParse(tb脉冲.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("设置圈内脉冲错误"); return; }
                int 圈内脉冲 = (int)(dspeed);

                if (te_圈数.Text.Length > 0)
                {
                    bool 完成状态 = await 滑台.设置位置(speed, 圈内脉冲);
                    if (!完成状态) { Console.WriteLine("滑台运行目标位置失败!"); }
                }
                else
                {
                    自动化CV测试平台.HumanUi.LocalNotice("圈数还未输入");
                }
            }, priority: 1);

        }

        private void bt_回原点_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm滑台.bt_回原点_Click")) return;
            Priorityqueue.添加_Task(async () =>
            {
                bool 完成状态 = await 滑台.回原点();
                if (!完成状态) { Console.WriteLine("滑台回原点位置失败!"); }

            }, priority: 1);

        }

        private void ti_实时数据_Tick(object sender, EventArgs e)
        {
            Priorityqueue.添加_Task(async () =>
            {
                int? 速度 = await 滑台.查询速度();
                if (速度 != null)
                {
                    la_电机速度.Text = $"电机速度:{速度}";
                }
            }, priority: 2);
        }
    }
}
