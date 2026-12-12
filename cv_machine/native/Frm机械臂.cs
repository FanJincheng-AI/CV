using System;

using System.Windows.Forms;


namespace 自动化CV测试平台
{
    public partial class Frm机械臂 : Form
    {


        public Frm机械臂()
        {
            InitializeComponent();

            pl设置.Controls.Clear();
            样粉瓶与粉桶架 点位 = new 样粉瓶与粉桶架();
            pl设置.Controls.Add(点位);
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Close();
        }

        private void bt样粉瓶与粉桶架_Click(object sender, EventArgs e)
        {
            pl设置.Controls.Clear();
            样粉瓶与粉桶架 点位 = new 样粉瓶与粉桶架();
            pl设置.Controls.Add(点位);
        }

        private void bt其他_Click(object sender, EventArgs e)
        {
            pl设置.Controls.Clear();
            其他机械臂点位设置 点位 = new 其他机械臂点位设置();
            pl设置.Controls.Add(点位);
        }

        private void bt粉桶架点位配置界面_Click(object sender, EventArgs e)
        {
            pl设置.Controls.Clear();
            粉桶架放回点位 点位 = new 粉桶架放回点位();
            pl设置.Controls.Add(点位);
        }
    }
}
