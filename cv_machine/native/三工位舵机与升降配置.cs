using System;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class 三工位舵机与升降配置 : Form
    {
        public 三工位舵机与升降配置()
        {
            InitializeComponent();
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }

        private void bt添加_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("三工位舵机与升降配置.bt添加_Click")) return;
            // 获取文本
            string 吸液旋转 = tb吸液区旋转.Text.Trim();
            string 吸液升降 = tb吸液区升降.Text.Trim();
            string 废液旋转 = tb废液区旋转.Text.Trim();
            string 废液升降 = tb废液区升降.Text.Trim();

            // 检查是否有空
            if (string.IsNullOrEmpty(吸液旋转) || string.IsNullOrEmpty(吸液升降) ||
                string.IsNullOrEmpty(废液旋转) || string.IsNullOrEmpty(废液升降))
            {
                自动化CV测试平台.HumanUi.LocalNotice("请将所有位置参数填写完整！", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            // 保存设置
            Setting.WriteItem("吸液区旋转", 吸液旋转);
            Setting.WriteItem("吸液区升降", 吸液升降);
            Setting.WriteItem("废液区旋转", 废液旋转);
            Setting.WriteItem("废液区升降", 废液升降);

            自动化CV测试平台.HumanUi.LocalNotice("参数保存成功！", "成功", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void 三工位舵机与升降配置_Load(object sender, EventArgs e)
        {
            string 吸液区旋转 = Setting.ReadItem("吸液区旋转");
            string 吸液区升降 = Setting.ReadItem("吸液区升降");
            string 废液区旋转 = Setting.ReadItem("废液区旋转");
            string 废液区升降 = Setting.ReadItem("废液区升降");

            tb吸液区旋转.Text = 吸液区旋转;
            tb吸液区升降.Text = 吸液区升降;
            tb废液区旋转.Text = 废液区旋转;
            tb废液区升降.Text = 废液区升降;
        }
    }
}
