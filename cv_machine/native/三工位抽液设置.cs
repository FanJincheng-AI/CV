using System;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 三工位抽液设置 : Form
    {
        public 三工位抽液设置()
        {
            InitializeComponent();
        }

        private void bt保存_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("三工位抽液设置.bt保存_Click")) return;
            Setting.WriteItem("一号抽液泵", te一号.Text);
            Setting.WriteItem("二号抽液泵", te二号.Text);
            Setting.WriteItem("三号抽液泵", te三号.Text);
        }

        private void 三工位抽液设置_Load(object sender, EventArgs e)
        {
            string 一号 = Setting.ReadItem("一号抽液泵");
            string 二号 = Setting.ReadItem("二号抽液泵");
            string 三号 = Setting.ReadItem("三号抽液泵");
            te一号.Text = 一号;
            te二号.Text = 二号;
            te三号.Text = 三号;
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }
    }
}
