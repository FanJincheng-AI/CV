using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    public partial class Frm样粉瓶 : Form
    {
        private List<(int row, int col, string groupName)> 左侧点位;
        private List<(int row, int col, string groupName)> 右侧点位;

        private static bool 是否返回 = false;

        public Frm样粉瓶(List<(int row, int col, string groupName)> 左侧点位, List<(int row, int col, string groupName)> 右侧点位)
        {
            this.左侧点位 = 左侧点位;
            this.右侧点位 = 右侧点位;
            InitializeComponent();
        }

        private void pl返回_Click(object sender, System.EventArgs e)
        {
            this.Close();
        }

        private void 样粉瓶_Click(object sender, System.EventArgs e)
        {
            if (sender is Button button)
            {
                button.BackColor = Color.Green;
                string data = button.Text;
                Frm单工位加液 单工位 = new Frm单工位加液(data);
                单工位.返回按钮隐藏();
                单工位.ShowDialog();

                if (是否返回)
                {
                    是否返回 = false;
                    button.BackColor = DefaultBackColor;
                }
            }
        }

        public static void 标志返回()
        {
            是否返回 = true;
        }

        private void Frm样粉瓶_Load(object sender, System.EventArgs e)
        {
            if (左侧点位 == null) { 自动化CV测试平台.HumanUi.LocalNotice("程序异常：左侧点位为空"); return; }
            if (右侧点位 == null) { 自动化CV测试平台.HumanUi.LocalNotice("程序异常：右侧点位为空"); return; }

            // 设置外层容器垂直排列
            fp_左点位列表.FlowDirection = FlowDirection.TopDown;
            fp_左点位列表.WrapContents = false;
            fp_左点位列表.AutoScroll = true;

            fp_右点位列表.FlowDirection = FlowDirection.TopDown;
            fp_右点位列表.WrapContents = false;
            fp_右点位列表.AutoScroll = true;

            // 添加左右点位
            添加点位(fp_左点位列表, 左侧点位, isLeft: true);
            添加点位(fp_右点位列表, 右侧点位, isLeft: false);
        }

        /// <summary>
        /// 将点位按行分组，并从右向左添加到容器中
        /// </summary>
        private void 添加点位(FlowLayoutPanel 容器, List<(int row, int col, string groupName)> 点位列表, bool isLeft)
        {
            int? 当前行 = null;
            FlowLayoutPanel 当前行容器 = null;

            foreach (var item in 点位列表)
            {
                // 行号变化 → 新建一排
                if (当前行 != item.row)
                {
                    当前行 = item.row;

                    当前行容器 = new FlowLayoutPanel
                    {
                        FlowDirection = FlowDirection.RightToLeft,
                        WrapContents = false,
                        AutoSize = true,
                        AutoSizeMode = AutoSizeMode.GrowAndShrink,
                        Margin = new Padding(0, 0, 0, 0)
                    };

                    容器.Controls.Add(当前行容器);
                }

                // 创建按钮
                Button button = new Button
                {
                    Text = isLeft
                        ? $"{item.groupName}{item.row + 1}-{item.col + 1}"
                        : $"{item.groupName}{item.row + 1}-{item.col + 1}",
                    Size = new Size(50, 35),
                    BackColor = Color.White
                };
                button.Click += 样粉瓶_Click;

                当前行容器.Controls.Add(button);
            }
        }
    }
}
