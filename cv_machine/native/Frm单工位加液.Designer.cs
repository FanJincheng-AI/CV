namespace 自动化CV测试平台
{
    partial class Frm单工位加液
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
            System.ComponentModel.ComponentResourceManager resources = new System.ComponentModel.ComponentResourceManager(typeof(Frm单工位加液));
            this.ti_实时数据 = new System.Windows.Forms.Timer(this.components);
            this.panel1 = new System.Windows.Forms.Panel();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.bt液体区 = new System.Windows.Forms.Button();
            this.bt废液区 = new System.Windows.Forms.Button();
            this.tb液体区 = new System.Windows.Forms.TextBox();
            this.label8 = new System.Windows.Forms.Label();
            this.tb废液区 = new System.Windows.Forms.TextBox();
            this.label7 = new System.Windows.Forms.Label();
            this.bt运行 = new System.Windows.Forms.Button();
            this.label5 = new System.Windows.Forms.Label();
            this.tb_加液量 = new System.Windows.Forms.TextBox();
            this.label6 = new System.Windows.Forms.Label();
            this.bt保存 = new System.Windows.Forms.Button();
            this.bt添加 = new System.Windows.Forms.Button();
            this.fp_孔位列表 = new System.Windows.Forms.FlowLayoutPanel();
            this.bt_旋转 = new System.Windows.Forms.Button();
            this.tb_舵机旋转角度 = new System.Windows.Forms.TextBox();
            this.label2 = new System.Windows.Forms.Label();
            this.label4 = new System.Windows.Forms.Label();
            this.bt_液量设置 = new System.Windows.Forms.Button();
            this.button2 = new System.Windows.Forms.Button();
            this.tb_排液量 = new System.Windows.Forms.TextBox();
            this.label3 = new System.Windows.Forms.Label();
            this.lb_当前状态 = new System.Windows.Forms.Label();
            this.bt_孔位设置 = new System.Windows.Forms.Button();
            this.tb_孔位 = new System.Windows.Forms.TextBox();
            this.label1 = new System.Windows.Forms.Label();
            this.te_地址 = new System.Windows.Forms.TextBox();
            this.la_电机速度 = new System.Windows.Forms.Label();
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // ti_实时数据
            // 
            this.ti_实时数据.Enabled = true;
            this.ti_实时数据.Interval = 2000;
            this.ti_实时数据.Tick += new System.EventHandler(this.ti_实时数据_Tick);
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = ((System.Drawing.Image)(resources.GetObject("panel1.BackgroundImage")));
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.bt液体区);
            this.panel1.Controls.Add(this.bt废液区);
            this.panel1.Controls.Add(this.tb液体区);
            this.panel1.Controls.Add(this.label8);
            this.panel1.Controls.Add(this.tb废液区);
            this.panel1.Controls.Add(this.label7);
            this.panel1.Controls.Add(this.bt运行);
            this.panel1.Controls.Add(this.label5);
            this.panel1.Controls.Add(this.tb_加液量);
            this.panel1.Controls.Add(this.label6);
            this.panel1.Controls.Add(this.bt保存);
            this.panel1.Controls.Add(this.bt添加);
            this.panel1.Controls.Add(this.fp_孔位列表);
            this.panel1.Controls.Add(this.bt_旋转);
            this.panel1.Controls.Add(this.tb_舵机旋转角度);
            this.panel1.Controls.Add(this.label2);
            this.panel1.Controls.Add(this.label4);
            this.panel1.Controls.Add(this.bt_液量设置);
            this.panel1.Controls.Add(this.button2);
            this.panel1.Controls.Add(this.tb_排液量);
            this.panel1.Controls.Add(this.label3);
            this.panel1.Controls.Add(this.lb_当前状态);
            this.panel1.Controls.Add(this.bt_孔位设置);
            this.panel1.Controls.Add(this.tb_孔位);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.te_地址);
            this.panel1.Controls.Add(this.la_电机速度);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(4);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 33;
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
            this.pl返回.TabIndex = 126;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // bt液体区
            // 
            this.bt液体区.Location = new System.Drawing.Point(1028, 81);
            this.bt液体区.Margin = new System.Windows.Forms.Padding(2);
            this.bt液体区.Name = "bt液体区";
            this.bt液体区.Size = new System.Drawing.Size(94, 40);
            this.bt液体区.TabIndex = 119;
            this.bt液体区.Text = "保存";
            this.bt液体区.UseVisualStyleBackColor = true;
            this.bt液体区.Click += new System.EventHandler(this.bt液体区_Click);
            // 
            // bt废液区
            // 
            this.bt废液区.Location = new System.Drawing.Point(1028, 123);
            this.bt废液区.Margin = new System.Windows.Forms.Padding(2);
            this.bt废液区.Name = "bt废液区";
            this.bt废液区.Size = new System.Drawing.Size(94, 40);
            this.bt废液区.TabIndex = 118;
            this.bt废液区.Text = "保存";
            this.bt废液区.UseVisualStyleBackColor = true;
            this.bt废液区.Click += new System.EventHandler(this.bt废液区_Click);
            // 
            // tb液体区
            // 
            this.tb液体区.Location = new System.Drawing.Point(870, 82);
            this.tb液体区.Margin = new System.Windows.Forms.Padding(2);
            this.tb液体区.Name = "tb液体区";
            this.tb液体区.Size = new System.Drawing.Size(108, 39);
            this.tb液体区.TabIndex = 117;
            this.tb液体区.Text = "650";
            // 
            // label8
            // 
            this.label8.AutoSize = true;
            this.label8.BackColor = System.Drawing.Color.Transparent;
            this.label8.ForeColor = System.Drawing.Color.White;
            this.label8.Location = new System.Drawing.Point(702, 85);
            this.label8.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label8.Name = "label8";
            this.label8.Size = new System.Drawing.Size(140, 31);
            this.label8.TabIndex = 116;
            this.label8.Text = "溶剂区角度:";
            // 
            // tb废液区
            // 
            this.tb废液区.Location = new System.Drawing.Point(870, 124);
            this.tb废液区.Margin = new System.Windows.Forms.Padding(2);
            this.tb废液区.Name = "tb废液区";
            this.tb废液区.Size = new System.Drawing.Size(108, 39);
            this.tb废液区.TabIndex = 115;
            this.tb废液区.Text = "0";
            // 
            // label7
            // 
            this.label7.AutoSize = true;
            this.label7.BackColor = System.Drawing.Color.Transparent;
            this.label7.ForeColor = System.Drawing.Color.White;
            this.label7.Location = new System.Drawing.Point(702, 127);
            this.label7.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label7.Name = "label7";
            this.label7.Size = new System.Drawing.Size(140, 31);
            this.label7.TabIndex = 114;
            this.label7.Text = "废液区角度:";
            // 
            // bt运行
            // 
            this.bt运行.Location = new System.Drawing.Point(806, 543);
            this.bt运行.Margin = new System.Windows.Forms.Padding(2);
            this.bt运行.Name = "bt运行";
            this.bt运行.Size = new System.Drawing.Size(316, 40);
            this.bt运行.TabIndex = 113;
            this.bt运行.Text = "运行";
            this.bt运行.UseVisualStyleBackColor = true;
            this.bt运行.Click += new System.EventHandler(this.bt运行_Click);
            // 
            // label5
            // 
            this.label5.AutoSize = true;
            this.label5.BackColor = System.Drawing.Color.Transparent;
            this.label5.ForeColor = System.Drawing.Color.White;
            this.label5.Location = new System.Drawing.Point(982, 367);
            this.label5.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label5.Name = "label5";
            this.label5.Size = new System.Drawing.Size(42, 31);
            this.label5.TabIndex = 112;
            this.label5.Text = "ml";
            // 
            // tb_加液量
            // 
            this.tb_加液量.Location = new System.Drawing.Point(870, 363);
            this.tb_加液量.Margin = new System.Windows.Forms.Padding(2);
            this.tb_加液量.Name = "tb_加液量";
            this.tb_加液量.Size = new System.Drawing.Size(108, 39);
            this.tb_加液量.TabIndex = 110;
            this.tb_加液量.Text = "1";
            // 
            // label6
            // 
            this.label6.AutoSize = true;
            this.label6.BackColor = System.Drawing.Color.Transparent;
            this.label6.ForeColor = System.Drawing.Color.White;
            this.label6.Location = new System.Drawing.Point(776, 367);
            this.label6.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label6.Name = "label6";
            this.label6.Size = new System.Drawing.Size(110, 31);
            this.label6.TabIndex = 109;
            this.label6.Text = "加液量：";
            // 
            // bt保存
            // 
            this.bt保存.Location = new System.Drawing.Point(806, 499);
            this.bt保存.Margin = new System.Windows.Forms.Padding(2);
            this.bt保存.Name = "bt保存";
            this.bt保存.Size = new System.Drawing.Size(316, 40);
            this.bt保存.TabIndex = 108;
            this.bt保存.Text = "保存";
            this.bt保存.UseVisualStyleBackColor = true;
            this.bt保存.Click += new System.EventHandler(this.bt保存_Click);
            // 
            // bt添加
            // 
            this.bt添加.Location = new System.Drawing.Point(806, 455);
            this.bt添加.Margin = new System.Windows.Forms.Padding(2);
            this.bt添加.Name = "bt添加";
            this.bt添加.Size = new System.Drawing.Size(316, 40);
            this.bt添加.TabIndex = 107;
            this.bt添加.Text = "添加";
            this.bt添加.UseVisualStyleBackColor = true;
            this.bt添加.Click += new System.EventHandler(this.bt添加_Click);
            // 
            // fp_孔位列表
            // 
            this.fp_孔位列表.AutoScroll = true;
            this.fp_孔位列表.AutoSizeMode = System.Windows.Forms.AutoSizeMode.GrowAndShrink;
            this.fp_孔位列表.Location = new System.Drawing.Point(70, 151);
            this.fp_孔位列表.Name = "fp_孔位列表";
            this.fp_孔位列表.Size = new System.Drawing.Size(627, 332);
            this.fp_孔位列表.TabIndex = 106;
            // 
            // bt_旋转
            // 
            this.bt_旋转.Location = new System.Drawing.Point(1028, 165);
            this.bt_旋转.Margin = new System.Windows.Forms.Padding(2);
            this.bt_旋转.Name = "bt_旋转";
            this.bt_旋转.Size = new System.Drawing.Size(94, 40);
            this.bt_旋转.TabIndex = 105;
            this.bt_旋转.Text = "旋转";
            this.bt_旋转.UseVisualStyleBackColor = true;
            this.bt_旋转.Click += new System.EventHandler(this.bt_旋转_Click);
            // 
            // tb_舵机旋转角度
            // 
            this.tb_舵机旋转角度.Location = new System.Drawing.Point(870, 166);
            this.tb_舵机旋转角度.Margin = new System.Windows.Forms.Padding(2);
            this.tb_舵机旋转角度.Name = "tb_舵机旋转角度";
            this.tb_舵机旋转角度.Size = new System.Drawing.Size(108, 39);
            this.tb_舵机旋转角度.TabIndex = 104;
            this.tb_舵机旋转角度.Text = "1";
            // 
            // label2
            // 
            this.label2.AutoSize = true;
            this.label2.BackColor = System.Drawing.Color.Transparent;
            this.label2.ForeColor = System.Drawing.Color.White;
            this.label2.Location = new System.Drawing.Point(702, 169);
            this.label2.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label2.Name = "label2";
            this.label2.Size = new System.Drawing.Size(164, 31);
            this.label2.TabIndex = 103;
            this.label2.Text = "舵机旋转角度:";
            // 
            // label4
            // 
            this.label4.AutoSize = true;
            this.label4.BackColor = System.Drawing.Color.Transparent;
            this.label4.ForeColor = System.Drawing.Color.White;
            this.label4.Location = new System.Drawing.Point(982, 324);
            this.label4.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label4.Name = "label4";
            this.label4.Size = new System.Drawing.Size(42, 31);
            this.label4.TabIndex = 102;
            this.label4.Text = "ml";
            // 
            // bt_液量设置
            // 
            this.bt_液量设置.Location = new System.Drawing.Point(1028, 320);
            this.bt_液量设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_液量设置.Name = "bt_液量设置";
            this.bt_液量设置.Size = new System.Drawing.Size(94, 78);
            this.bt_液量设置.TabIndex = 101;
            this.bt_液量设置.Text = "设置";
            this.bt_液量设置.UseVisualStyleBackColor = true;
            this.bt_液量设置.Click += new System.EventHandler(this.bt_液量设置_Click);
            // 
            // button2
            // 
            this.button2.Location = new System.Drawing.Point(806, 411);
            this.button2.Margin = new System.Windows.Forms.Padding(2);
            this.button2.Name = "button2";
            this.button2.Size = new System.Drawing.Size(316, 40);
            this.button2.TabIndex = 100;
            this.button2.Text = "复位";
            this.button2.UseVisualStyleBackColor = true;
            this.button2.Click += new System.EventHandler(this.bt_复位_Click);
            // 
            // tb_排液量
            // 
            this.tb_排液量.Location = new System.Drawing.Point(870, 320);
            this.tb_排液量.Margin = new System.Windows.Forms.Padding(2);
            this.tb_排液量.Name = "tb_排液量";
            this.tb_排液量.Size = new System.Drawing.Size(108, 39);
            this.tb_排液量.TabIndex = 99;
            this.tb_排液量.Text = "1";
            // 
            // label3
            // 
            this.label3.AutoSize = true;
            this.label3.BackColor = System.Drawing.Color.Transparent;
            this.label3.ForeColor = System.Drawing.Color.White;
            this.label3.Location = new System.Drawing.Point(776, 324);
            this.label3.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label3.Name = "label3";
            this.label3.Size = new System.Drawing.Size(110, 31);
            this.label3.TabIndex = 98;
            this.label3.Text = "排液量：";
            // 
            // lb_当前状态
            // 
            this.lb_当前状态.AutoSize = true;
            this.lb_当前状态.BackColor = System.Drawing.Color.Transparent;
            this.lb_当前状态.ForeColor = System.Drawing.Color.White;
            this.lb_当前状态.Location = new System.Drawing.Point(982, 228);
            this.lb_当前状态.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.lb_当前状态.Name = "lb_当前状态";
            this.lb_当前状态.Size = new System.Drawing.Size(134, 31);
            this.lb_当前状态.TabIndex = 97;
            this.lb_当前状态.Text = "当前状态：";
            // 
            // bt_孔位设置
            // 
            this.bt_孔位设置.Location = new System.Drawing.Point(1028, 272);
            this.bt_孔位设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_孔位设置.Name = "bt_孔位设置";
            this.bt_孔位设置.Size = new System.Drawing.Size(94, 40);
            this.bt_孔位设置.TabIndex = 96;
            this.bt_孔位设置.Text = "设置";
            this.bt_孔位设置.UseVisualStyleBackColor = true;
            this.bt_孔位设置.Click += new System.EventHandler(this.bt_孔位_Click);
            // 
            // tb_孔位
            // 
            this.tb_孔位.Location = new System.Drawing.Point(870, 274);
            this.tb_孔位.Margin = new System.Windows.Forms.Padding(2);
            this.tb_孔位.Name = "tb_孔位";
            this.tb_孔位.Size = new System.Drawing.Size(108, 39);
            this.tb_孔位.TabIndex = 92;
            this.tb_孔位.Text = "1";
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(800, 277);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(86, 31);
            this.label1.TabIndex = 91;
            this.label1.Text = "孔位：";
            // 
            // te_地址
            // 
            this.te_地址.Location = new System.Drawing.Point(870, 225);
            this.te_地址.Margin = new System.Windows.Forms.Padding(2);
            this.te_地址.Name = "te_地址";
            this.te_地址.Size = new System.Drawing.Size(108, 39);
            this.te_地址.TabIndex = 90;
            this.te_地址.Text = "1";
            this.te_地址.TextChanged += new System.EventHandler(this.te_地址_TextChanged);
            // 
            // la_电机速度
            // 
            this.la_电机速度.AutoSize = true;
            this.la_电机速度.BackColor = System.Drawing.Color.Transparent;
            this.la_电机速度.ForeColor = System.Drawing.Color.White;
            this.la_电机速度.Location = new System.Drawing.Point(800, 228);
            this.la_电机速度.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_电机速度.Name = "la_电机速度";
            this.la_电机速度.Size = new System.Drawing.Size(86, 31);
            this.la_电机速度.TabIndex = 87;
            this.la_电机速度.Text = "地址：";
            // 
            // Frm单工位加液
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
            this.Name = "Frm单工位加液";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "单工位加液";
            this.Load += new System.EventHandler(this.Frm单工位加液_Load);
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Label la_电机速度;
        private System.Windows.Forms.TextBox tb_孔位;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.TextBox te_地址;
        private System.Windows.Forms.Label lb_当前状态;
        private System.Windows.Forms.Button bt_孔位设置;
        private System.Windows.Forms.Button button2;
        private System.Windows.Forms.TextBox tb_排液量;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.Label label4;
        private System.Windows.Forms.Button bt_液量设置;
        private System.Windows.Forms.Timer ti_实时数据;
        private System.Windows.Forms.TextBox tb_舵机旋转角度;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.Button bt_旋转;
        private System.Windows.Forms.FlowLayoutPanel fp_孔位列表;
        private System.Windows.Forms.Button bt添加;
        private System.Windows.Forms.Button bt保存;
        private System.Windows.Forms.Label label5;
        private System.Windows.Forms.TextBox tb_加液量;
        private System.Windows.Forms.Label label6;
        private System.Windows.Forms.Button bt运行;
        private System.Windows.Forms.Button bt液体区;
        private System.Windows.Forms.Button bt废液区;
        private System.Windows.Forms.TextBox tb液体区;
        private System.Windows.Forms.Label label8;
        private System.Windows.Forms.TextBox tb废液区;
        private System.Windows.Forms.Label label7;
        private System.Windows.Forms.Panel pl返回;
    }
}