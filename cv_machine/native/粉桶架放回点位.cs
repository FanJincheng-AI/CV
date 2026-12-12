using System;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 粉桶架放回点位 : UserControl
    {
        public 粉桶架放回点位()
        {
            InitializeComponent();
        }
        private void bt按钮_Click(object sender, EventArgs e)
        {
            try
            {
                Button button = sender as Button;
                if (button != null)
                {
                    string data = button.Text;
                    Frm机械臂设置 frm = new Frm机械臂设置(data);
                    frm.ShowDialog();
                }

            }
            catch (Exception) { }
        }
    }
}
