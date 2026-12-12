using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class Frm粉桶架 : Form
    {
        public static Dictionary<string, string> list = new Dictionary<string, string>();//存储列表现有数据
        private string bh_样粉瓶编号 = "";
        public Frm粉桶架(string data)
        {
            InitializeComponent();
            bh_样粉瓶编号 = data;
            list.Clear();
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }

        private void 粉桶架_Click(object sender, EventArgs e)
        {
            Button btn = sender as Button;
            if (btn != null)
            {
                string 编号 = btn.Text;

                if (btn.BackColor == Color.Red)
                {
                    btn.BackColor = Color.White;

                    if (list.ContainsKey(编号))
                    {
                        list.Remove(编号);
                    }
                }
                else
                {
                    var form = new 设置质量和精度();
                    if (form.ShowDialog() == DialogResult.OK)
                    {
                        string 质量 = form.SelectedQuality;
                        string 精度 = form.SelectedPrecision;

                        string 值 = $"质量: {质量}, 精度: {精度}";

                        btn.BackColor = Color.Red;

                        if (!list.ContainsKey(编号))
                        {
                            list.Add(编号, 值);
                        }
                        else
                        {
                            list[编号] = 值;
                        }
                    }
                }
            }
        }



        private void bt_添加设置_Click(object sender, EventArgs e)
        {
            // 深拷贝 list 字典传过去
            Frm主界面.dictionary.Add(bh_样粉瓶编号, new Dictionary<string, string>(list));
            this.Close();
        }

    }
}
