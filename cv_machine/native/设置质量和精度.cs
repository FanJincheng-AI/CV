using System;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 设置质量和精度 : Form
    {
        public 设置质量和精度()
        {
            InitializeComponent();
        }

        private void bt确定_Click(object sender, EventArgs e)
        {
            if (tb质量.Text != "" || bx_质量标准.Text != "")
            {
                this.DialogResult = DialogResult.OK;
                this.Close();
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请先输入数据！");
                return;
            }
        }

        public string SelectedQuality
        {
            get { return tb质量.Text?.ToString() ?? ""; }
        }

        public string SelectedPrecision
        {
            get { return bx_质量标准.Text?.ToString() ?? ""; }
        }

    }
}
