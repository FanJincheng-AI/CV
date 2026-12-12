namespace 自动化CV测试平台
{
    partial class Frm三工位移液模组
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
            this.ti_实时数据 = new System.Windows.Forms.Timer(this.components);
            this.panel1 = new System.Windows.Forms.Panel();
            this.bt舵机与升降配置 = new System.Windows.Forms.Button();
            this.bt抽液设置 = new System.Windows.Forms.Button();
            this.cb是否移动 = new System.Windows.Forms.CheckBox();
            this.bt复位 = new System.Windows.Forms.Button();
            this.bt旋转 = new System.Windows.Forms.Button();
            this.tb旋转角度 = new System.Windows.Forms.TextBox();
            this.label5 = new System.Windows.Forms.Label();
            this.bt升降 = new System.Windows.Forms.Button();
            this.tb升降步数 = new System.Windows.Forms.TextBox();
            this.label6 = new System.Windows.Forms.Label();
            this.bt运行 = new System.Windows.Forms.Button();
            this.bt保存 = new System.Windows.Forms.Button();
            this.tb_排孔位 = new System.Windows.Forms.TextBox();
            this.label2 = new System.Windows.Forms.Label();
            this.bt添加 = new System.Windows.Forms.Button();
            this.groupBox1 = new System.Windows.Forms.GroupBox();
            this.fp多工位运动列表 = new System.Windows.Forms.FlowLayoutPanel();
            this.tb_抽孔位 = new System.Windows.Forms.TextBox();
            this.te_地址 = new System.Windows.Forms.TextBox();
            this.label4 = new System.Windows.Forms.Label();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.bt_液量设置 = new System.Windows.Forms.Button();
            this.la_电机速度 = new System.Windows.Forms.Label();
            this.button2 = new System.Windows.Forms.Button();
            this.tb_液量 = new System.Windows.Forms.TextBox();
            this.label1 = new System.Windows.Forms.Label();
            this.label3 = new System.Windows.Forms.Label();
            this.lb_当前状态 = new System.Windows.Forms.Label();
            this.panel1.SuspendLayout();
            this.groupBox1.SuspendLayout();
            this.SuspendLayout();
            // 
            // ti_实时数据
            // 
            this.ti_实时数据.Enabled = true;
            this.ti_实时数据.Interval = 500;
            this.ti_实时数据.Tick += new System.EventHandler(this.ti_实时数据_Tick);
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.bt舵机与升降配置);
            this.panel1.Controls.Add(this.bt抽液设置);
            this.panel1.Controls.Add(this.cb是否移动);
            this.panel1.Controls.Add(this.bt复位);
            this.panel1.Controls.Add(this.bt旋转);
            this.panel1.Controls.Add(this.tb旋转角度);
            this.panel1.Controls.Add(this.label5);
            this.panel1.Controls.Add(this.bt升降);
            this.panel1.Controls.Add(this.tb升降步数);
            this.panel1.Controls.Add(this.label6);
            this.panel1.Controls.Add(this.bt运行);
            this.panel1.Controls.Add(this.bt保存);
            this.panel1.Controls.Add(this.tb_排孔位);
            this.panel1.Controls.Add(this.label2);
            this.panel1.Controls.Add(this.bt添加);
            this.panel1.Controls.Add(this.groupBox1);
            this.panel1.Controls.Add(this.tb_抽孔位);
            this.panel1.Controls.Add(this.te_地址);
            this.panel1.Controls.Add(this.label4);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.bt_液量设置);
            this.panel1.Controls.Add(this.la_电机速度);
            this.panel1.Controls.Add(this.button2);
            this.panel1.Controls.Add(this.tb_液量);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.label3);
            this.panel1.Controls.Add(this.lb_当前状态);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(4);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 32;
            // 
            // bt舵机与升降配置
            // 
            this.bt舵机与升降配置.Location = new System.Drawing.Point(786, 560);
            this.bt舵机与升降配置.Margin = new System.Windows.Forms.Padding(2);
            this.bt舵机与升降配置.Name = "bt舵机与升降配置";
            this.bt舵机与升降配置.Size = new System.Drawing.Size(414, 40);
            this.bt舵机与升降配置.TabIndex = 129;
            this.bt舵机与升降配置.Text = "舵机与升降配置";
            this.bt舵机与升降配置.UseVisualStyleBackColor = true;
            this.bt舵机与升降配置.Click += new System.EventHandler(this.bt舵机与升降配置_Click);
            // 
            // bt抽液设置
            // 
            this.bt抽液设置.Location = new System.Drawing.Point(786, 516);
            this.bt抽液设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt抽液设置.Name = "bt抽液设置";
            this.bt抽液设置.Size = new System.Drawing.Size(414, 40);
            this.bt抽液设置.TabIndex = 128;
            this.bt抽液设置.Text = "抽液设置";
            this.bt抽液设置.UseVisualStyleBackColor = true;
            this.bt抽液设置.Click += new System.EventHandler(this.bt抽液设置_Click);
            // 
            // cb是否移动
            // 
            this.cb是否移动.AutoSize = true;
            this.cb是否移动.BackColor = System.Drawing.Color.Transparent;
            this.cb是否移动.ForeColor = System.Drawing.Color.White;
            this.cb是否移动.Location = new System.Drawing.Point(786, 300);
            this.cb是否移动.Name = "cb是否移动";
            this.cb是否移动.Size = new System.Drawing.Size(180, 35);
            this.cb是否移动.TabIndex = 127;
            this.cb是否移动.Text = "是否移动舵机";
            this.cb是否移动.UseVisualStyleBackColor = false;
            // 
            // bt复位
            // 
            this.bt复位.Location = new System.Drawing.Point(1144, 132);
            this.bt复位.Margin = new System.Windows.Forms.Padding(2);
            this.bt复位.Name = "bt复位";
            this.bt复位.Size = new System.Drawing.Size(73, 40);
            this.bt复位.TabIndex = 126;
            this.bt复位.Text = "复位";
            this.bt复位.UseVisualStyleBackColor = true;
            this.bt复位.Click += new System.EventHandler(this.bt复位_Click);
            // 
            // bt旋转
            // 
            this.bt旋转.Location = new System.Drawing.Point(1067, 86);
            this.bt旋转.Margin = new System.Windows.Forms.Padding(2);
            this.bt旋转.Name = "bt旋转";
            this.bt旋转.Size = new System.Drawing.Size(127, 40);
            this.bt旋转.TabIndex = 125;
            this.bt旋转.Text = "设置";
            this.bt旋转.UseVisualStyleBackColor = true;
            this.bt旋转.Click += new System.EventHandler(this.bt旋转_Click);
            // 
            // tb旋转角度
            // 
            this.tb旋转角度.Location = new System.Drawing.Point(892, 82);
            this.tb旋转角度.Margin = new System.Windows.Forms.Padding(2);
            this.tb旋转角度.Name = "tb旋转角度";
            this.tb旋转角度.Size = new System.Drawing.Size(136, 39);
            this.tb旋转角度.TabIndex = 124;
            this.tb旋转角度.Text = "1";
            // 
            // label5
            // 
            this.label5.AutoSize = true;
            this.label5.BackColor = System.Drawing.Color.Transparent;
            this.label5.ForeColor = System.Drawing.Color.White;
            this.label5.Location = new System.Drawing.Point(774, 86);
            this.label5.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label5.Name = "label5";
            this.label5.Size = new System.Drawing.Size(134, 31);
            this.label5.TabIndex = 123;
            this.label5.Text = "舵机旋转：";
            // 
            // bt升降
            // 
            this.bt升降.Location = new System.Drawing.Point(1067, 132);
            this.bt升降.Margin = new System.Windows.Forms.Padding(2);
            this.bt升降.Name = "bt升降";
            this.bt升降.Size = new System.Drawing.Size(73, 40);
            this.bt升降.TabIndex = 122;
            this.bt升降.Text = "设置";
            this.bt升降.UseVisualStyleBackColor = true;
            this.bt升降.Click += new System.EventHandler(this.bt升降_Click);
            // 
            // tb升降步数
            // 
            this.tb升降步数.Location = new System.Drawing.Point(892, 128);
            this.tb升降步数.Margin = new System.Windows.Forms.Padding(2);
            this.tb升降步数.Name = "tb升降步数";
            this.tb升降步数.Size = new System.Drawing.Size(136, 39);
            this.tb升降步数.TabIndex = 121;
            this.tb升降步数.Text = "1";
            // 
            // label6
            // 
            this.label6.AutoSize = true;
            this.label6.BackColor = System.Drawing.Color.Transparent;
            this.label6.ForeColor = System.Drawing.Color.White;
            this.label6.Location = new System.Drawing.Point(774, 132);
            this.label6.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label6.Name = "label6";
            this.label6.Size = new System.Drawing.Size(134, 31);
            this.label6.TabIndex = 120;
            this.label6.Text = "电机升降：";
            // 
            // bt运行
            // 
            this.bt运行.Location = new System.Drawing.Point(786, 472);
            this.bt运行.Margin = new System.Windows.Forms.Padding(2);
            this.bt运行.Name = "bt运行";
            this.bt运行.Size = new System.Drawing.Size(414, 40);
            this.bt运行.TabIndex = 119;
            this.bt运行.Text = "运行";
            this.bt运行.UseVisualStyleBackColor = true;
            this.bt运行.Click += new System.EventHandler(this.bt运行_Click);
            // 
            // bt保存
            // 
            this.bt保存.Location = new System.Drawing.Point(786, 428);
            this.bt保存.Margin = new System.Windows.Forms.Padding(2);
            this.bt保存.Name = "bt保存";
            this.bt保存.Size = new System.Drawing.Size(414, 40);
            this.bt保存.TabIndex = 118;
            this.bt保存.Text = "保存";
            this.bt保存.UseVisualStyleBackColor = true;
            this.bt保存.Click += new System.EventHandler(this.bt保存_Click);
            // 
            // tb_排孔位
            // 
            this.tb_排孔位.Location = new System.Drawing.Point(1086, 269);
            this.tb_排孔位.Margin = new System.Windows.Forms.Padding(2);
            this.tb_排孔位.Name = "tb_排孔位";
            this.tb_排孔位.Size = new System.Drawing.Size(108, 39);
            this.tb_排孔位.TabIndex = 117;
            this.tb_排孔位.Text = "1";
            // 
            // label2
            // 
            this.label2.AutoSize = true;
            this.label2.BackColor = System.Drawing.Color.Transparent;
            this.label2.ForeColor = System.Drawing.Color.White;
            this.label2.Location = new System.Drawing.Point(986, 269);
            this.label2.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label2.Name = "label2";
            this.label2.Size = new System.Drawing.Size(110, 31);
            this.label2.TabIndex = 116;
            this.label2.Text = "排孔位：";
            // 
            // bt添加
            // 
            this.bt添加.Location = new System.Drawing.Point(786, 384);
            this.bt添加.Margin = new System.Windows.Forms.Padding(2);
            this.bt添加.Name = "bt添加";
            this.bt添加.Size = new System.Drawing.Size(414, 40);
            this.bt添加.TabIndex = 115;
            this.bt添加.Text = "添加";
            this.bt添加.UseVisualStyleBackColor = true;
            this.bt添加.Click += new System.EventHandler(this.bt添加_Click);
            // 
            // groupBox1
            // 
            this.groupBox1.BackColor = System.Drawing.Color.Transparent;
            this.groupBox1.Controls.Add(this.fp多工位运动列表);
            this.groupBox1.ForeColor = System.Drawing.Color.White;
            this.groupBox1.Location = new System.Drawing.Point(29, 97);
            this.groupBox1.Name = "groupBox1";
            this.groupBox1.Size = new System.Drawing.Size(740, 457);
            this.groupBox1.TabIndex = 114;
            this.groupBox1.TabStop = false;
            this.groupBox1.Text = "多工位运动流程列表";
            // 
            // fp多工位运动列表
            // 
            this.fp多工位运动列表.AutoScroll = true;
            this.fp多工位运动列表.Dock = System.Windows.Forms.DockStyle.Fill;
            this.fp多工位运动列表.Location = new System.Drawing.Point(3, 35);
            this.fp多工位运动列表.Name = "fp多工位运动列表";
            this.fp多工位运动列表.Size = new System.Drawing.Size(734, 419);
            this.fp多工位运动列表.TabIndex = 0;
            // 
            // tb_抽孔位
            // 
            this.tb_抽孔位.Location = new System.Drawing.Point(874, 266);
            this.tb_抽孔位.Margin = new System.Windows.Forms.Padding(2);
            this.tb_抽孔位.Name = "tb_抽孔位";
            this.tb_抽孔位.Size = new System.Drawing.Size(108, 39);
            this.tb_抽孔位.TabIndex = 106;
            this.tb_抽孔位.Text = "1";
            // 
            // te_地址
            // 
            this.te_地址.Location = new System.Drawing.Point(874, 180);
            this.te_地址.Margin = new System.Windows.Forms.Padding(2);
            this.te_地址.Name = "te_地址";
            this.te_地址.Size = new System.Drawing.Size(108, 39);
            this.te_地址.TabIndex = 104;
            this.te_地址.Text = "1";
            this.te_地址.TextChanged += new System.EventHandler(this.te_地址_TextChanged);
            // 
            // label4
            // 
            this.label4.AutoSize = true;
            this.label4.BackColor = System.Drawing.Color.Transparent;
            this.label4.ForeColor = System.Drawing.Color.White;
            this.label4.Location = new System.Drawing.Point(986, 227);
            this.label4.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label4.Name = "label4";
            this.label4.Size = new System.Drawing.Size(42, 31);
            this.label4.TabIndex = 113;
            this.label4.Text = "ml";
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
            // bt_液量设置
            // 
            this.bt_液量设置.Location = new System.Drawing.Point(1032, 223);
            this.bt_液量设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_液量设置.Name = "bt_液量设置";
            this.bt_液量设置.Size = new System.Drawing.Size(162, 40);
            this.bt_液量设置.TabIndex = 112;
            this.bt_液量设置.Text = "设置";
            this.bt_液量设置.UseVisualStyleBackColor = true;
            this.bt_液量设置.Click += new System.EventHandler(this.bt_液量设置_Click);
            // 
            // la_电机速度
            // 
            this.la_电机速度.AutoSize = true;
            this.la_电机速度.BackColor = System.Drawing.Color.Transparent;
            this.la_电机速度.ForeColor = System.Drawing.Color.White;
            this.la_电机速度.Location = new System.Drawing.Point(804, 183);
            this.la_电机速度.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_电机速度.Name = "la_电机速度";
            this.la_电机速度.Size = new System.Drawing.Size(86, 31);
            this.la_电机速度.TabIndex = 103;
            this.la_电机速度.Text = "地址：";
            // 
            // button2
            // 
            this.button2.Location = new System.Drawing.Point(786, 340);
            this.button2.Margin = new System.Windows.Forms.Padding(2);
            this.button2.Name = "button2";
            this.button2.Size = new System.Drawing.Size(414, 40);
            this.button2.TabIndex = 111;
            this.button2.Text = "复位";
            this.button2.UseVisualStyleBackColor = true;
            this.button2.Click += new System.EventHandler(this.bt_复位_Click);
            // 
            // tb_液量
            // 
            this.tb_液量.Location = new System.Drawing.Point(874, 223);
            this.tb_液量.Margin = new System.Windows.Forms.Padding(2);
            this.tb_液量.Name = "tb_液量";
            this.tb_液量.Size = new System.Drawing.Size(108, 39);
            this.tb_液量.TabIndex = 110;
            this.tb_液量.Text = "1";
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(774, 266);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(110, 31);
            this.label1.TabIndex = 105;
            this.label1.Text = "抽孔位：";
            // 
            // label3
            // 
            this.label3.AutoSize = true;
            this.label3.BackColor = System.Drawing.Color.Transparent;
            this.label3.ForeColor = System.Drawing.Color.White;
            this.label3.Location = new System.Drawing.Point(804, 227);
            this.label3.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label3.Name = "label3";
            this.label3.Size = new System.Drawing.Size(86, 31);
            this.label3.TabIndex = 109;
            this.label3.Text = "液量：";
            // 
            // lb_当前状态
            // 
            this.lb_当前状态.AutoSize = true;
            this.lb_当前状态.BackColor = System.Drawing.Color.Transparent;
            this.lb_当前状态.ForeColor = System.Drawing.Color.White;
            this.lb_当前状态.Location = new System.Drawing.Point(986, 183);
            this.lb_当前状态.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.lb_当前状态.Name = "lb_当前状态";
            this.lb_当前状态.Size = new System.Drawing.Size(134, 31);
            this.lb_当前状态.TabIndex = 108;
            this.lb_当前状态.Text = "当前状态：";
            // 
            // Frm三工位移液模组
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
            this.Name = "Frm三工位移液模组";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "三工位移液模组";
            this.Load += new System.EventHandler(this.Frm三工位移液模组_Load);
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.groupBox1.ResumeLayout(false);
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.TextBox tb_抽孔位;
        private System.Windows.Forms.TextBox te_地址;
        private System.Windows.Forms.Label label4;
        private System.Windows.Forms.Button bt_液量设置;
        private System.Windows.Forms.Label la_电机速度;
        private System.Windows.Forms.Button button2;
        private System.Windows.Forms.TextBox tb_液量;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.Label lb_当前状态;
        private System.Windows.Forms.Timer ti_实时数据;
        private System.Windows.Forms.GroupBox groupBox1;
        private System.Windows.Forms.FlowLayoutPanel fp多工位运动列表;
        private System.Windows.Forms.Button bt添加;
        private System.Windows.Forms.TextBox tb_排孔位;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.Button bt保存;
        private System.Windows.Forms.Button bt运行;
        private System.Windows.Forms.Button bt旋转;
        private System.Windows.Forms.TextBox tb旋转角度;
        private System.Windows.Forms.Label label5;
        private System.Windows.Forms.Button bt升降;
        private System.Windows.Forms.TextBox tb升降步数;
        private System.Windows.Forms.Label label6;
        private System.Windows.Forms.Button bt复位;
        private System.Windows.Forms.CheckBox cb是否移动;
        private System.Windows.Forms.Button bt抽液设置;
        private System.Windows.Forms.Button bt舵机与升降配置;
    }
}