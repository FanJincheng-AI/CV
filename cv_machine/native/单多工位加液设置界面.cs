using System;
using System.Collections.Generic;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 单多工位加液设置界面 : UserControl
    {
        public 单多工位加液设置界面()
        {
            InitializeComponent();
        }

        public void 设置(string 孔位, string 排液量, string 加液量)
        {
            try
            {
                tb_孔位.Text = 孔位;
                tb_排液量.Text = 排液量;
                tb加液量.Text = 加液量;
            }
            catch (Exception) { }
        }

        public Dictionary<string, int> 查询()
        {
            Dictionary<string, int> dict = new Dictionary<string, int>();
            dict["孔位"] = int.Parse(tb_孔位.Text);
            dict["排液量"] = int.Parse(tb_排液量.Text);
            dict["加液量"] = int.Parse(tb加液量.Text);
            return dict;
        }

        private void bt删除_Click(object sender, EventArgs e)
        {
            try
            {
                if (this.Parent != null)
                {
                    this.Parent.Controls.Remove(this);
                    this.Dispose();
                }
            }
            catch (Exception) { }
        }
    }
}
