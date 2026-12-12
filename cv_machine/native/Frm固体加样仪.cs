using System;
using System.Threading.Tasks;
using System.Windows.Forms;
using 自动化CV测试平台.控制类;

namespace 自动化CV测试平台
{
    public partial class Frm固体加样仪 : Form
    {
        public Frm固体加样仪()
        {
            InitializeComponent();
        }

        private void pl返回_Click(object sender, EventArgs e)
        {
            this.Dispose();
        }

        public void bt_舱门复位(object sender, EventArgs e)
        {
            Task.Run(async () =>
            {
                bool 完成状态 = await 固体加样仪.舱门复位();
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("舱门复位完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("舱门复位失败!"); }
            });


        }

        public void bt_粉筒对齐(Object sender, EventArgs e)
        {
            Task.Run(async () =>
            {
                bool 完成状态 = await 固体加样仪.粉筒对齐();
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("粉筒对齐完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("粉筒对齐失败!"); }
            });
        }


        public void bt_舱门最大(object sender, EventArgs e)
        {

            Task.Run(async () =>
            {
                bool 完成状态 = await 固体加样仪.舱门最大();
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("舱门最大完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("舱门最大失败!"); }
            });
        }

        public void bt_中止加料指令(object sender, EventArgs e)
        {
            Task.Run(async () =>
            {
                bool 完成状态 = await 固体加样仪.中止加料指令();
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("中止加料指令完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("中止加料指令失败!"); }
            });
        }

        public void bt_出料_Click(object sender, EventArgs e)
        {
            if (!Frm主界面.serialPort1.IsOpen) { 自动化CV测试平台.HumanUi.LocalNotice("当前串口还未打开"); return; }

            decimal dspeed = 0;
            if (decimal.TryParse(te_质量.Text, out dspeed) == false) { 自动化CV测试平台.HumanUi.LocalNotice("质量错误"); return; }
            int speed = (int)(dspeed * 10);

            int 质量标准 = 0;
            if (bx_质量标准.Text == null || bx_质量标准.Text == "") { 自动化CV测试平台.HumanUi.LocalNotice("请先选择质量标准！"); return; }
            switch (bx_质量标准.Text)
            {
                case "标准":
                    质量标准 = 1;
                    break;
                case "精细":
                    质量标准 = 2;
                    break;
            }
            Task.Run(async () =>
            {
                var (完成状态, 当前质量) = await 固体加样仪.出料(speed, 质量标准);
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("出料指令完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("出料指令失败!"); }
            });
        }


        public void bt_复位升降杆_Click(object sender, EventArgs e)
        {
            Task.Run(async () =>
            {
                bool 完成状态 = await 固体加样仪.复位升降杆();
                if (完成状态) { 自动化CV测试平台.HumanUi.LocalNotice("复位升降杆指令完成!"); } else { 自动化CV测试平台.HumanUi.LocalNotice("复位升降杆指令失败!"); }
            });
        }
        private void bt设置_Click(object sender, EventArgs e)
        {
            Task.Run(async () =>
            {
                try
                {
                    bool 设置状态 = await 固体加样仪.设置地址(int.Parse(tb设备地址.Text));
                    if (设置状态) { 自动化CV测试平台.HumanUi.LocalNotice("设置设备地址成功"); return; } else { 自动化CV测试平台.HumanUi.LocalNotice("设置设备地址失败!"); return; }
                }
                catch (Exception) { }
            });
        }

        public void ti_实时数据_Tick(object sender, EventArgs e)
        {

            if (!Frm主界面.serialPort1.IsOpen) { return; }

            Priorityqueue.添加_Task(async () =>
            {

                byte[] comd = Modbus.Command03(2, 0x37, 3);

                await Task.Run(() => comd = Frm主界面.COM1Comand(comd));
                Console.WriteLine($"固体加样仪的数据{comd}");
                if (comd != null)
                {
                    int data = ((int)comd[3] * 256 + (int)comd[4]);
                    la_舱门状态.Text = $"舱门状态: {(data == 0 ? "执行任务中" : data == 1 ? "已复位" : (data == 2 ? "已移动到挡板与粉筒对齐" : (data == 3 ? "已开至最大" : "无状态")))}";
                    data = ((int)comd[7] * 256 + (int)comd[8]);
                    la_当前质量.Text = $"当前质量{data / 10}mg";
                }
            }, priority: 2);
        }

        private void te_质量_TextChanged(object sender, EventArgs e)
        {
            参数.质量 = te_质量.Text;
        }

        private void bx_质量标准_TextChanged(object sender, EventArgs e)
        {
            参数.精度 = bx_质量标准.Text;
        }


    }

    public static class 参数
    {
        public static string 质量 { get; set; }
        public static string 精度 { get; set; }
    }
}
