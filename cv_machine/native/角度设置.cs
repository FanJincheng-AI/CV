using System;
using System.Collections.Generic;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 角度设置 : UserControl
    {
        public 角度设置()
        {
            InitializeComponent();
        }

        public void setdata(string 类型, string 关节1, string 关节2, string 关节3, string 关节4, string 关节5, string 关节6)
        {
            try
            {
                switch (类型)
                {
                    case "中间":
                        la类型.Text = 类型;
                        tb关节1.Text = 关节1;
                        tb关节2.Text = 关节2;
                        tb关节3.Text = 关节3;
                        tb关节4.Text = 关节4;
                        tb关节5.Text = 关节5;
                        tb关节6.Text = 关节6;
                        break;
                    case "终止":
                        la类型.Text = 类型;
                        tb关节1.Text = 关节1;
                        tb关节2.Text = 关节2;
                        tb关节3.Text = 关节3;
                        tb关节4.Text = 关节4;
                        tb关节5.Text = 关节5;
                        tb关节6.Text = 关节6;
                        break;
                }
            }
            catch (Exception) { }
        }

        public Dictionary<string, int> GetData()
        {
            try
            {
                Dictionary<string, int> dict = new Dictionary<string, int>();
                dict["关节1"] = int.Parse(tb关节1.Text);
                dict["关节2"] = int.Parse(tb关节2.Text);
                dict["关节3"] = int.Parse(tb关节3.Text);
                dict["关节4"] = int.Parse(tb关节4.Text);
                dict["关节5"] = int.Parse(tb关节5.Text);
                dict["关节6"] = int.Parse(tb关节6.Text);
                return dict;
            }
            catch (Exception ex)
            {
                Console.WriteLine("获取数据出错: " + ex.Message);
                return new Dictionary<string, int>();
            }
        }

        public int Get类型()
        {
            string 类型数据 = "中间";
            int data = (类型数据 == la类型.Text ? 1 : 0);
            return data;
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

        private void bt上升_Click(object sender, EventArgs e)
        {
            Control btn = sender as Control;

            Control currentControl = btn.Parent;

            Control parent = currentControl;
            while (parent != null && !(parent is Frm机械臂设置))
            {
                parent = parent.Parent;
            }

            if (parent is Frm机械臂设置 mechArm)
            {
                FlowLayoutPanel fp = mechArm.点位容器;

                int index = fp.Controls.GetChildIndex(currentControl);
                if (index > 0)
                {
                    fp.Controls.SetChildIndex(currentControl, index - 1);
                }
            }
        }

        private void bt下降_Click(object sender, EventArgs e)
        {
            Control btn = sender as Control;

            Control currentControl = btn.Parent;

            Control parent = currentControl;
            while (parent != null && !(parent is Frm机械臂设置))
            {
                parent = parent.Parent;
            }

            if (parent is Frm机械臂设置 mechArm)
            {
                FlowLayoutPanel fp = mechArm.点位容器;

                int index = fp.Controls.GetChildIndex(currentControl);
                if (index < fp.Controls.Count - 1)
                {
                    // 将当前控件移动到下一个位置
                    fp.Controls.SetChildIndex(currentControl, index + 1);
                }
            }
        }

    }
}
