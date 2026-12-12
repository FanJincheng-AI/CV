using System;
using System.Windows.Forms;
using ECCore;

namespace 自动化CV测试平台
{
    public partial class 分析仪参数设置 : Form
    {
        private string 样品瓶编号;
        public 分析仪参数设置(string 样品瓶编号)
        {
            InitializeComponent();
            this.样品瓶编号 = 样品瓶编号;
        }

        private void bt确认_Click(object sender, EventArgs e)
        {
            分析仪参数 分析仪参数 = new 分析仪参数();
            分析仪参数.是否使用初始电位 = cb初始电位是否使用.Text != "最初电位(V)";

            float 开始电位值;
            if (float.TryParse(tb开始电位.Text, out 开始电位值))
            {
                分析仪参数.开始电位 = 开始电位值;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的开始电位数值！");
                return;
            }

            switch (cb开始电位类型.Text)
            {
                case "vs Ref":
                    分析仪参数.开始电位的参考类型 = (int)VSType.VSRefType;
                    break;
                case "vs OC":
                    分析仪参数.开始电位的参考类型 = (int)VSType.VSOCType;
                    break;
            }

            float 顶点电位1;
            if (float.TryParse(tb顶点电位1.Text, out 顶点电位1))
            {
                分析仪参数.顶点电位1 = 顶点电位1;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的顶点电位1数值！");
                return;
            }

            switch (cb顶点电位1类型.Text)
            {
                case "vs Ref":
                    分析仪参数.顶点电位1参考类型 = (int)VSType.VSRefType;
                    break;
                case "vs OC":
                    分析仪参数.顶点电位1参考类型 = (int)VSType.VSOCType;
                    break;
            }

            float 顶点电位2;
            if (float.TryParse(tb顶点电位2.Text, out 顶点电位2))
            {
                分析仪参数.顶点电位2 = 顶点电位2;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的顶点电位2数值！");
                return;
            }

            switch (cb顶点电位2类型.Text)
            {
                case "vs Ref":
                    分析仪参数.顶点电位2参考类型 = (int)VSType.VSRefType;
                    break;
                case "vs OC":
                    分析仪参数.顶点电位2参考类型 = (int)VSType.VSOCType;
                    break;
            }

            分析仪参数.是否使用最终电位 = cb最终电位是否使用.Text != "不使用";

            float 最终电位值;
            if (float.TryParse(tb最终电位.Text, out 最终电位值))
            {
                分析仪参数.最终电位 = 最终电位值;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的最终电位值数值！");
                return;
            }

            switch (cb最终电位类型.Text)
            {
                case "vs Ref":
                    分析仪参数.最终电位参考类型 = (int)VSType.VSRefType;
                    break;
                case "vs OC":
                    分析仪参数.最终电位参考类型 = (int)VSType.VSOCType;
                    break;
            }

            float 扫描速率;
            if (float.TryParse(tb扫描速率.Text, out 扫描速率))
            {
                分析仪参数.扫描速率 = 扫描速率;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的扫描速率数值！");
                return;
            }

            int 扫描圈数;
            if (int.TryParse(tb循环次数.Text, out 扫描圈数))
            {
                分析仪参数.扫描圈数 = 扫描圈数;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的扫描圈数数值！");
                return;
            }

            分析仪参数.电压量程是否自动 = cb电压量程是否自动滤波.Checked ? 1 : 0;
            分析仪参数.电压量程 = cb电压量程.Text;

            分析仪参数.电流量程是否自动 = cb电流量程是否自动滤波.Checked ? 1 : 0;
            分析仪参数.电流量程 = cb电流量程.Text;

            分析仪参数.电压滤波是否自动 = cb电压滤波是否自动滤波.Checked ? 1 : 0;
            分析仪参数.电压滤波 = cb电压滤波.Text;

            分析仪参数.电流滤波是否自动 = cb电流滤波是否自动滤波.Checked ? 1 : 0;
            分析仪参数.电流滤波 = cb电流滤波.Text;

            float 静置时间;
            if (float.TryParse(tb静置时间.Text, out 静置时间))
            {
                分析仪参数.静置时间 = 静置时间;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的静置时间数值！");
                return;
            }

            float 电位间隔;
            if (float.TryParse(tb电位采样间隔.Text, out 电位间隔))
            {
                分析仪参数.电位间隔 = 电位间隔;
            }
            else
            {
                自动化CV测试平台.HumanUi.LocalNotice("请输入合法的静置时间数值！");
                return;
            }

            Frm主界面.分析仪参数设置.Add(样品瓶编号, 分析仪参数);
            this.Dispose();

            Frm粉桶架 frm = new Frm粉桶架(样品瓶编号);
            frm.ShowDialog();
        }

        private void tb开始电位_TextChanged(object sender, EventArgs e)
        {

        }

        private void cb开始电位类型_SelectedIndexChanged(object sender, EventArgs e)
        {

        }
    }
}
