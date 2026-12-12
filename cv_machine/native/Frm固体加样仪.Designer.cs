namespace 自动化CV测试平台
{
    partial class Frm固体加样仪
    {
        /// <summary>
        /// Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        /// Clean up any resources being used.
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        /// <summary>
        /// Required method for Designer support - do not modify
        /// the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            this.components = new System.ComponentModel.Container();
            this.panel1 = new System.Windows.Forms.Panel();
            this.bt设置 = new System.Windows.Forms.Button();
            this.tb设备地址 = new System.Windows.Forms.TextBox();
            this.label4 = new System.Windows.Forms.Label();
            this.label3 = new System.Windows.Forms.Label();
            this.bx_质量标准 = new System.Windows.Forms.ComboBox();
            this.label2 = new System.Windows.Forms.Label();
            this.te_质量 = new System.Windows.Forms.TextBox();
            this.label1 = new System.Windows.Forms.Label();
            this.la_当前质量 = new System.Windows.Forms.Label();
            this.bt_复位升降杆 = new System.Windows.Forms.Button();
            this.bt_出料 = new System.Windows.Forms.Button();
            this.bt_中止加料 = new System.Windows.Forms.Button();
            this.bt_最大 = new System.Windows.Forms.Button();
            this.bt_对齐 = new System.Windows.Forms.Button();
            this.bt_复位 = new System.Windows.Forms.Button();
            this.la_舱门状态 = new System.Windows.Forms.Label();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.ti_实时数据 = new System.Windows.Forms.Timer(this.components);
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.bt设置);
            this.panel1.Controls.Add(this.tb设备地址);
            this.panel1.Controls.Add(this.label4);
            this.panel1.Controls.Add(this.label3);
            this.panel1.Controls.Add(this.bx_质量标准);
            this.panel1.Controls.Add(this.label2);
            this.panel1.Controls.Add(this.te_质量);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.la_当前质量);
            this.panel1.Controls.Add(this.bt_复位升降杆);
            this.panel1.Controls.Add(this.bt_出料);
            this.panel1.Controls.Add(this.bt_中止加料);
            this.panel1.Controls.Add(this.bt_最大);
            this.panel1.Controls.Add(this.bt_对齐);
            this.panel1.Controls.Add(this.bt_复位);
            this.panel1.Controls.Add(this.la_舱门状态);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(4);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 34;
            // 
            // bt设置
            // 
            this.bt设置.Location = new System.Drawing.Point(749, 426);
            this.bt设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt设置.Name = "bt设置";
            this.bt设置.Size = new System.Drawing.Size(94, 39);
            this.bt设置.TabIndex = 109;
            this.bt设置.Text = "设置";
            this.bt设置.UseVisualStyleBackColor = true;
            this.bt设置.Click += new System.EventHandler(this.bt设置_Click);
            // 
            // tb设备地址
            // 
            this.tb设备地址.Location = new System.Drawing.Point(615, 426);
            this.tb设备地址.Margin = new System.Windows.Forms.Padding(2);
            this.tb设备地址.Name = "tb设备地址";
            this.tb设备地址.Size = new System.Drawing.Size(128, 39);
            this.tb设备地址.TabIndex = 108;
            this.tb设备地址.Text = "2";
            // 
            // label4
            // 
            this.label4.AutoSize = true;
            this.label4.BackColor = System.Drawing.Color.Transparent;
            this.label4.ForeColor = System.Drawing.Color.White;
            this.label4.Location = new System.Drawing.Point(447, 426);
            this.label4.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label4.Name = "label4";
            this.label4.Size = new System.Drawing.Size(164, 31);
            this.label4.TabIndex = 107;
            this.label4.Text = "设置设备地址:";
            // 
            // label3
            // 
            this.label3.AutoSize = true;
            this.label3.BackColor = System.Drawing.Color.Transparent;
            this.label3.ForeColor = System.Drawing.Color.White;
            this.label3.Location = new System.Drawing.Point(692, 331);
            this.label3.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label3.Name = "label3";
            this.label3.Size = new System.Drawing.Size(51, 31);
            this.label3.TabIndex = 106;
            this.label3.Text = "mg";
            // 
            // bx_质量标准
            // 
            this.bx_质量标准.DropDownStyle = System.Windows.Forms.ComboBoxStyle.DropDownList;
            this.bx_质量标准.FormattingEnabled = true;
            this.bx_质量标准.Items.AddRange(new object[] {
            "标准",
            "精细"});
            this.bx_质量标准.Location = new System.Drawing.Point(569, 376);
            this.bx_质量标准.Margin = new System.Windows.Forms.Padding(4);
            this.bx_质量标准.Name = "bx_质量标准";
            this.bx_质量标准.Size = new System.Drawing.Size(174, 39);
            this.bx_质量标准.TabIndex = 105;
            this.bx_质量标准.UseWaitCursor = true;
            this.bx_质量标准.TextChanged += new System.EventHandler(this.bx_质量标准_TextChanged);
            // 
            // label2
            // 
            this.label2.AutoSize = true;
            this.label2.BackColor = System.Drawing.Color.Transparent;
            this.label2.ForeColor = System.Drawing.Color.White;
            this.label2.Location = new System.Drawing.Point(447, 379);
            this.label2.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label2.Name = "label2";
            this.label2.Size = new System.Drawing.Size(116, 31);
            this.label2.TabIndex = 104;
            this.label2.Text = "质量标准:";
            // 
            // te_质量
            // 
            this.te_质量.Location = new System.Drawing.Point(519, 328);
            this.te_质量.Margin = new System.Windows.Forms.Padding(2);
            this.te_质量.Name = "te_质量";
            this.te_质量.Size = new System.Drawing.Size(169, 39);
            this.te_质量.TabIndex = 103;
            this.te_质量.Text = "1";
            this.te_质量.TextChanged += new System.EventHandler(this.te_质量_TextChanged);
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(447, 331);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(68, 31);
            this.label1.TabIndex = 102;
            this.label1.Text = "质量:";
            // 
            // la_当前质量
            // 
            this.la_当前质量.AutoSize = true;
            this.la_当前质量.BackColor = System.Drawing.Color.Transparent;
            this.la_当前质量.ForeColor = System.Drawing.Color.White;
            this.la_当前质量.Location = new System.Drawing.Point(747, 287);
            this.la_当前质量.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_当前质量.Name = "la_当前质量";
            this.la_当前质量.Size = new System.Drawing.Size(206, 31);
            this.la_当前质量.TabIndex = 101;
            this.la_当前质量.Text = "当前质量：无质量";
            // 
            // bt_复位升降杆
            // 
            this.bt_复位升降杆.Location = new System.Drawing.Point(453, 282);
            this.bt_复位升降杆.Margin = new System.Windows.Forms.Padding(2);
            this.bt_复位升降杆.Name = "bt_复位升降杆";
            this.bt_复位升降杆.Size = new System.Drawing.Size(290, 40);
            this.bt_复位升降杆.TabIndex = 100;
            this.bt_复位升降杆.Text = "复位升降杆";
            this.bt_复位升降杆.UseVisualStyleBackColor = true;
            this.bt_复位升降杆.Click += new System.EventHandler(this.bt_复位升降杆_Click);
            // 
            // bt_出料
            // 
            this.bt_出料.Location = new System.Drawing.Point(749, 328);
            this.bt_出料.Margin = new System.Windows.Forms.Padding(2);
            this.bt_出料.Name = "bt_出料";
            this.bt_出料.Size = new System.Drawing.Size(94, 86);
            this.bt_出料.TabIndex = 99;
            this.bt_出料.Text = "出料";
            this.bt_出料.UseVisualStyleBackColor = true;
            this.bt_出料.Click += new System.EventHandler(this.bt_出料_Click);
            // 
            // bt_中止加料
            // 
            this.bt_中止加料.Location = new System.Drawing.Point(453, 238);
            this.bt_中止加料.Margin = new System.Windows.Forms.Padding(2);
            this.bt_中止加料.Name = "bt_中止加料";
            this.bt_中止加料.Size = new System.Drawing.Size(290, 40);
            this.bt_中止加料.TabIndex = 98;
            this.bt_中止加料.Text = "中止加料";
            this.bt_中止加料.UseVisualStyleBackColor = true;
            this.bt_中止加料.Click += new System.EventHandler(this.bt_中止加料指令);
            // 
            // bt_最大
            // 
            this.bt_最大.Location = new System.Drawing.Point(649, 194);
            this.bt_最大.Margin = new System.Windows.Forms.Padding(2);
            this.bt_最大.Name = "bt_最大";
            this.bt_最大.Size = new System.Drawing.Size(94, 40);
            this.bt_最大.TabIndex = 97;
            this.bt_最大.Text = "最大";
            this.bt_最大.UseVisualStyleBackColor = true;
            this.bt_最大.Click += new System.EventHandler(this.bt_舱门最大);
            // 
            // bt_对齐
            // 
            this.bt_对齐.Location = new System.Drawing.Point(551, 194);
            this.bt_对齐.Margin = new System.Windows.Forms.Padding(2);
            this.bt_对齐.Name = "bt_对齐";
            this.bt_对齐.Size = new System.Drawing.Size(94, 40);
            this.bt_对齐.TabIndex = 96;
            this.bt_对齐.Text = "对齐";
            this.bt_对齐.UseVisualStyleBackColor = true;
            this.bt_对齐.Click += new System.EventHandler(this.bt_粉筒对齐);
            // 
            // bt_复位
            // 
            this.bt_复位.Location = new System.Drawing.Point(453, 194);
            this.bt_复位.Margin = new System.Windows.Forms.Padding(2);
            this.bt_复位.Name = "bt_复位";
            this.bt_复位.Size = new System.Drawing.Size(94, 40);
            this.bt_复位.TabIndex = 95;
            this.bt_复位.Text = "复位";
            this.bt_复位.UseVisualStyleBackColor = true;
            this.bt_复位.Click += new System.EventHandler(this.bt_舱门复位);
            // 
            // la_舱门状态
            // 
            this.la_舱门状态.AutoSize = true;
            this.la_舱门状态.BackColor = System.Drawing.Color.Transparent;
            this.la_舱门状态.ForeColor = System.Drawing.Color.White;
            this.la_舱门状态.Location = new System.Drawing.Point(747, 199);
            this.la_舱门状态.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_舱门状态.Name = "la_舱门状态";
            this.la_舱门状态.Size = new System.Drawing.Size(206, 31);
            this.la_舱门状态.TabIndex = 87;
            this.la_舱门状态.Text = "舱门状态：无状态";
            // 
            // pl返回
            // 
            this.pl返回.BackColor = System.Drawing.Color.Transparent;
            this.pl返回.BackgroundImage = global::自动化CV测试平台.Properties.Resources.image_1x;
            this.pl返回.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pl返回.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl返回.Location = new System.Drawing.Point(29, 14);
            this.pl返回.Margin = new System.Windows.Forms.Padding(2);
            this.pl返回.Name = "pl返回";
            this.pl返回.Size = new System.Drawing.Size(78, 65);
            this.pl返回.TabIndex = 30;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // ti_实时数据
            // 
            this.ti_实时数据.Enabled = true;
            this.ti_实时数据.Interval = 500;
            this.ti_实时数据.Tick += new System.EventHandler(this.ti_实时数据_Tick);
            // 
            // Frm固体加样仪
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.Font = new System.Drawing.Font("微软雅黑", 14.25F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Margin = new System.Windows.Forms.Padding(2);
            this.MaximizeBox = false;
            this.MinimizeBox = false;
            this.Name = "Frm固体加样仪";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "固体加样仪";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.Label la_舱门状态;
        private System.Windows.Forms.Button bt_中止加料;
        private System.Windows.Forms.Button bt_最大;
        private System.Windows.Forms.Button bt_对齐;
        private System.Windows.Forms.Button bt_复位;
        private System.Windows.Forms.Label la_当前质量;
        private System.Windows.Forms.Button bt_复位升降杆;
        private System.Windows.Forms.Button bt_出料;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.TextBox te_质量;
        private System.Windows.Forms.ComboBox bx_质量标准;
        private System.Windows.Forms.Timer ti_实时数据;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.Button bt设置;
        private System.Windows.Forms.TextBox tb设备地址;
        private System.Windows.Forms.Label label4;
    }
}