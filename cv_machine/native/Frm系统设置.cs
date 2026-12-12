using System;
using System.IO.Ports;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class Frm系统设置 : Form
    {
        private string 保存目录路径 = "";
        public Frm系统设置()
        {
            InitializeComponent();
            String[] ports = SerialPort.GetPortNames();
            if (ports.Length > 0)
            {
                cmb串口号1.Items.AddRange(ports);
                cmb串口号1.SelectedIndex = 0;
                cmb串口2.Items.AddRange(ports);
                cmb串口2.SelectedIndex = 0;
            }
            cmb串口号1.Text = Setting.ReadItem("串口号1");
            cmb串口2.Text = Setting.ReadItem("移液模组串口号");
            tb机器人IP地址.Text = Setting.ReadItem("机械臂IP");
            tb端口号.Text = Setting.ReadItem("机械臂端口");
            tb路径.Text = Setting.ReadItem("分析仪保存路径");
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Close();
        }

        private void btn保存_Click(object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm系统设置.btn保存_Click")) return;
            Setting.WriteItem("串口号1", cmb串口号1.Text);
        }

        private void bt_保存_Click(Object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm系统设置.bt_保存_Click")) return;
            Setting.WriteItem("移液模组串口号", cmb串口2.Text);
        }

        private void bt_机械臂_Clilck(Object sender, EventArgs e)
        {
            if (!HumanUi.TryMutation("Frm系统设置.bt_机械臂_Clilck")) return;
            Setting.WriteItem("机械臂IP", tb机器人IP地址.Text);
            Setting.WriteItem("机械臂端口", tb端口号.Text);
        }

        private void bt选择_Click(object sender, EventArgs e)
        {
            using (FolderBrowserDialog folderDialog = new FolderBrowserDialog())
            {
                folderDialog.Description = "请选择保存数据的文件夹";

                if (folderDialog.ShowDialog() == DialogResult.OK)
                {
                    保存目录路径 = folderDialog.SelectedPath;
                    tb路径.Text = 保存目录路径;
                    Setting.WriteItem("分析仪保存路径", 保存目录路径);
                    自动化CV测试平台.HumanUi.LocalNotice($"已选择保存路径：\n{保存目录路径}", "路径已设置", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
            }
        }
    }
}
