using System;
using System.Collections.Generic;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 多工位设置界面 : UserControl
    {
        public 多工位设置界面()
        {
            InitializeComponent();
        }

        public void 设置(string 抽孔位, string 液量, string 排孔位, string 角度, string 步数, bool 是否移动)
        {
            try
            {
                tb_抽孔位.Text = 抽孔位;
                tb_液量.Text = 液量;
                tb_排孔位.Text = 排孔位;
                tb角度.Text = 角度;
                tb步数.Text = 步数;
                cb是否移动.Checked = 是否移动;
            }
            catch (Exception) { }
        }

        public Dictionary<string, object> 查询()
        {
            Dictionary<string, object> dict = new Dictionary<string, object>();
            dict["抽孔位"] = int.Parse(tb_抽孔位.Text);
            dict["液量"] = double.Parse(tb_液量.Text);
            dict["排孔位"] = int.Parse(tb_排孔位.Text);
            dict["舵机角度"] = int.Parse(tb角度.Text);
            dict["电机升降"] = int.Parse(tb步数.Text);
            dict["是否移动"] = cb是否移动.Checked;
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
