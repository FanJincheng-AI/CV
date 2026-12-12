namespace 自动化CV测试平台
{
    partial class Frm主界面
    {
        /// <summary>
        /// 必需的设计器变量。
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        /// 清理所有正在使用的资源。
        /// </summary>
        /// <param name="disposing">如果应释放托管资源，为 true；否则为 false。</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows 窗体设计器生成的代码

        /// <summary>
        /// 设计器支持所需的方法 - 不要修改
        /// 使用代码编辑器修改此方法的内容。
        /// </summary>
        private void InitializeComponent()
        {
            this.components = new System.ComponentModel.Container();
            System.ComponentModel.ComponentResourceManager resources = new System.ComponentModel.ComponentResourceManager(typeof(Frm主界面));
            this.tim时间 = new System.Windows.Forms.Timer(this.components);
            this.panel1 = new System.Windows.Forms.Panel();
            this.button3 = new System.Windows.Forms.Button();
            this.pl滑台 = new System.Windows.Forms.Panel();
            this.pl单工位移液模组 = new System.Windows.Forms.Panel();
            this.button2 = new System.Windows.Forms.Button();
            this.label1 = new System.Windows.Forms.Label();
            this.tb金属域间隔 = new System.Windows.Forms.TextBox();
            this.label9 = new System.Windows.Forms.Label();
            this.te粉桶 = new System.Windows.Forms.TextBox();
            this.label10 = new System.Windows.Forms.Label();
            this.te样粉 = new System.Windows.Forms.TextBox();
            this.button1 = new System.Windows.Forms.Button();
            this.bt_复位 = new System.Windows.Forms.Button();
            this.bt_开始 = new System.Windows.Forms.Button();
            this.lb连接状态 = new System.Windows.Forms.Label();
            this.pl三工位移液模组 = new System.Windows.Forms.Panel();
            this.pl系统设置 = new System.Windows.Forms.Panel();
            this.pl固体加样仪 = new System.Windows.Forms.Panel();
            this.pl机械臂 = new System.Windows.Forms.Panel();
            this.lb时间 = new System.Windows.Forms.Label();
            this.panel5 = new System.Windows.Forms.Panel();
            this.pl粉桶架 = new System.Windows.Forms.Panel();
            this.pl关闭 = new System.Windows.Forms.Panel();
            this.pl最小化 = new System.Windows.Forms.Panel();
            this.pl金属浴 = new System.Windows.Forms.Panel();
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // tim时间
            // 
            this.tim时间.Enabled = true;
            this.tim时间.Interval = 1000;
            this.tim时间.Tick += new System.EventHandler(this.tim时间_Tick);
            // 
            // panel1
            // 
            this.panel1.BackColor = System.Drawing.Color.Transparent;
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.主界面;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.button3);
            this.panel1.Controls.Add(this.pl滑台);
            this.panel1.Controls.Add(this.pl单工位移液模组);
            this.panel1.Controls.Add(this.button2);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.tb金属域间隔);
            this.panel1.Controls.Add(this.label9);
            this.panel1.Controls.Add(this.te粉桶);
            this.panel1.Controls.Add(this.label10);
            this.panel1.Controls.Add(this.te样粉);
            this.panel1.Controls.Add(this.button1);
            this.panel1.Controls.Add(this.bt_复位);
            this.panel1.Controls.Add(this.bt_开始);
            this.panel1.Controls.Add(this.lb连接状态);
            this.panel1.Controls.Add(this.pl三工位移液模组);
            this.panel1.Controls.Add(this.pl系统设置);
            this.panel1.Controls.Add(this.pl固体加样仪);
            this.panel1.Controls.Add(this.pl机械臂);
            this.panel1.Controls.Add(this.lb时间);
            this.panel1.Controls.Add(this.panel5);
            this.panel1.Controls.Add(this.pl粉桶架);
            this.panel1.Controls.Add(this.pl关闭);
            this.panel1.Controls.Add(this.pl最小化);
            this.panel1.Controls.Add(this.pl金属浴);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(2);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 28;
            this.panel1.MouseDown += new System.Windows.Forms.MouseEventHandler(this.鼠标按下);
            // 
            // button3
            // 
            this.button3.Location = new System.Drawing.Point(1075, 443);
            this.button3.Name = "button3";
            this.button3.Size = new System.Drawing.Size(111, 37);
            this.button3.TabIndex = 99;
            this.button3.Text = "测试2";
            this.button3.UseVisualStyleBackColor = true;
            this.button3.Visible = false;
            this.button3.Click += new System.EventHandler(this.button3_Click);
            // 
            // pl滑台
            // 
            this.pl滑台.BackgroundImage = global::自动化CV测试平台.Properties.Resources.滑台;
            this.pl滑台.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl滑台.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl滑台.Location = new System.Drawing.Point(431, 382);
            this.pl滑台.Margin = new System.Windows.Forms.Padding(2);
            this.pl滑台.Name = "pl滑台";
            this.pl滑台.Size = new System.Drawing.Size(75, 117);
            this.pl滑台.TabIndex = 33;
            this.pl滑台.Click += new System.EventHandler(this.pl滑台_Click);
            // 
            // pl单工位移液模组
            // 
            this.pl单工位移液模组.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_17;
            this.pl单工位移液模组.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl单工位移液模组.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl单工位移液模组.Location = new System.Drawing.Point(496, 223);
            this.pl单工位移液模组.Margin = new System.Windows.Forms.Padding(2);
            this.pl单工位移液模组.Name = "pl单工位移液模组";
            this.pl单工位移液模组.Size = new System.Drawing.Size(75, 128);
            this.pl单工位移液模组.TabIndex = 36;
            this.pl单工位移液模组.Click += new System.EventHandler(this.pl单工位移液模组_Click);
            // 
            // button2
            // 
            this.button2.Location = new System.Drawing.Point(1075, 486);
            this.button2.Name = "button2";
            this.button2.Size = new System.Drawing.Size(111, 37);
            this.button2.TabIndex = 98;
            this.button2.Text = "测试";
            this.button2.UseVisualStyleBackColor = true;
            this.button2.Click += new System.EventHandler(this.button2_Click);
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(110, 532);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(128, 30);
            this.label1.TabIndex = 96;
            this.label1.Text = "金属浴间隔";
            // 
            // tb金属域间隔
            // 
            this.tb金属域间隔.Location = new System.Drawing.Point(242, 528);
            this.tb金属域间隔.Margin = new System.Windows.Forms.Padding(2);
            this.tb金属域间隔.Name = "tb金属域间隔";
            this.tb金属域间隔.Size = new System.Drawing.Size(108, 38);
            this.tb金属域间隔.TabIndex = 97;
            this.tb金属域间隔.Text = "3.5";
            // 
            // label9
            // 
            this.label9.AutoSize = true;
            this.label9.BackColor = System.Drawing.Color.Transparent;
            this.label9.ForeColor = System.Drawing.Color.White;
            this.label9.Location = new System.Drawing.Point(352, 532);
            this.label9.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label9.Name = "label9";
            this.label9.Size = new System.Drawing.Size(128, 30);
            this.label9.TabIndex = 92;
            this.label9.Text = "样品瓶间隔";
            // 
            // te粉桶
            // 
            this.te粉桶.Location = new System.Drawing.Point(728, 528);
            this.te粉桶.Margin = new System.Windows.Forms.Padding(2);
            this.te粉桶.Name = "te粉桶";
            this.te粉桶.Size = new System.Drawing.Size(108, 38);
            this.te粉桶.TabIndex = 95;
            this.te粉桶.Text = "4.5";
            // 
            // label10
            // 
            this.label10.AutoSize = true;
            this.label10.BackColor = System.Drawing.Color.Transparent;
            this.label10.ForeColor = System.Drawing.Color.White;
            this.label10.Location = new System.Drawing.Point(596, 532);
            this.label10.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label10.Name = "label10";
            this.label10.Size = new System.Drawing.Size(128, 30);
            this.label10.TabIndex = 94;
            this.label10.Text = "粉桶架间隔";
            // 
            // te样粉
            // 
            this.te样粉.Location = new System.Drawing.Point(484, 528);
            this.te样粉.Margin = new System.Windows.Forms.Padding(2);
            this.te样粉.Name = "te样粉";
            this.te样粉.Size = new System.Drawing.Size(108, 38);
            this.te样粉.TabIndex = 93;
            this.te样粉.Text = "2.47";
            // 
            // button1
            // 
            this.button1.Location = new System.Drawing.Point(841, 529);
            this.button1.Name = "button1";
            this.button1.Size = new System.Drawing.Size(111, 37);
            this.button1.TabIndex = 46;
            this.button1.Text = "分析";
            this.button1.UseVisualStyleBackColor = true;
            this.button1.Click += new System.EventHandler(this.button1_Click);
            // 
            // bt_复位
            // 
            this.bt_复位.Location = new System.Drawing.Point(958, 529);
            this.bt_复位.Name = "bt_复位";
            this.bt_复位.Size = new System.Drawing.Size(111, 37);
            this.bt_复位.TabIndex = 45;
            this.bt_复位.Text = "复位";
            this.bt_复位.UseVisualStyleBackColor = true;
            this.bt_复位.Click += new System.EventHandler(this.bt_复位_Click);
            // 
            // bt_开始
            // 
            this.bt_开始.Location = new System.Drawing.Point(1075, 529);
            this.bt_开始.Name = "bt_开始";
            this.bt_开始.Size = new System.Drawing.Size(111, 37);
            this.bt_开始.TabIndex = 44;
            this.bt_开始.Text = "开始";
            this.bt_开始.UseVisualStyleBackColor = true;
            this.bt_开始.Click += new System.EventHandler(this.bt_开始_Click);
            // 
            // lb连接状态
            // 
            this.lb连接状态.AutoSize = true;
            this.lb连接状态.ForeColor = System.Drawing.Color.Red;
            this.lb连接状态.Location = new System.Drawing.Point(538, 60);
            this.lb连接状态.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.lb连接状态.Name = "lb连接状态";
            this.lb连接状态.Size = new System.Drawing.Size(0, 30);
            this.lb连接状态.TabIndex = 43;
            // 
            // pl三工位移液模组
            // 
            this.pl三工位移液模组.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_17;
            this.pl三工位移液模组.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl三工位移液模组.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl三工位移液模组.Location = new System.Drawing.Point(333, 234);
            this.pl三工位移液模组.Margin = new System.Windows.Forms.Padding(2);
            this.pl三工位移液模组.Name = "pl三工位移液模组";
            this.pl三工位移液模组.Size = new System.Drawing.Size(75, 128);
            this.pl三工位移液模组.TabIndex = 42;
            this.pl三工位移液模组.Click += new System.EventHandler(this.pl三工位移液模组_Click);
            // 
            // pl系统设置
            // 
            this.pl系统设置.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_15;
            this.pl系统设置.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl系统设置.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl系统设置.Location = new System.Drawing.Point(163, 214);
            this.pl系统设置.Margin = new System.Windows.Forms.Padding(2);
            this.pl系统设置.Name = "pl系统设置";
            this.pl系统设置.Size = new System.Drawing.Size(75, 128);
            this.pl系统设置.TabIndex = 40;
            this.pl系统设置.Click += new System.EventHandler(this.pl系统设置_Click);
            // 
            // pl固体加样仪
            // 
            this.pl固体加样仪.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_18;
            this.pl固体加样仪.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl固体加样仪.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl固体加样仪.Location = new System.Drawing.Point(709, 131);
            this.pl固体加样仪.Margin = new System.Windows.Forms.Padding(2);
            this.pl固体加样仪.Name = "pl固体加样仪";
            this.pl固体加样仪.Size = new System.Drawing.Size(75, 128);
            this.pl固体加样仪.TabIndex = 34;
            this.pl固体加样仪.Click += new System.EventHandler(this.pl固体加样仪_Click);
            // 
            // pl机械臂
            // 
            this.pl机械臂.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_20;
            this.pl机械臂.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl机械臂.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl机械臂.Location = new System.Drawing.Point(867, 371);
            this.pl机械臂.Margin = new System.Windows.Forms.Padding(2);
            this.pl机械臂.Name = "pl机械臂";
            this.pl机械臂.Size = new System.Drawing.Size(75, 128);
            this.pl机械臂.TabIndex = 34;
            this.pl机械臂.Click += new System.EventHandler(this.pl机械臂_Click);
            // 
            // lb时间
            // 
            this.lb时间.AutoSize = true;
            this.lb时间.ForeColor = System.Drawing.Color.White;
            this.lb时间.Location = new System.Drawing.Point(878, 65);
            this.lb时间.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.lb时间.Name = "lb时间";
            this.lb时间.Size = new System.Drawing.Size(234, 30);
            this.lb时间.TabIndex = 32;
            this.lb时间.Text = "2025-04-05 18:25:00";
            // 
            // panel5
            // 
            this.panel5.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_42;
            this.panel5.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.panel5.Location = new System.Drawing.Point(826, 60);
            this.panel5.Margin = new System.Windows.Forms.Padding(2);
            this.panel5.Name = "panel5";
            this.panel5.Size = new System.Drawing.Size(46, 35);
            this.panel5.TabIndex = 31;
            // 
            // pl粉桶架
            // 
            this.pl粉桶架.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_19;
            this.pl粉桶架.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl粉桶架.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl粉桶架.Location = new System.Drawing.Point(958, 112);
            this.pl粉桶架.Margin = new System.Windows.Forms.Padding(2);
            this.pl粉桶架.Name = "pl粉桶架";
            this.pl粉桶架.Size = new System.Drawing.Size(75, 128);
            this.pl粉桶架.TabIndex = 30;
            this.pl粉桶架.Visible = false;
            this.pl粉桶架.Click += new System.EventHandler(this.pl粉桶架_Click);
            // 
            // pl关闭
            // 
            this.pl关闭.BackColor = System.Drawing.Color.Transparent;
            this.pl关闭.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_23;
            this.pl关闭.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl关闭.Location = new System.Drawing.Point(1199, 2);
            this.pl关闭.Margin = new System.Windows.Forms.Padding(2);
            this.pl关闭.Name = "pl关闭";
            this.pl关闭.Size = new System.Drawing.Size(54, 48);
            this.pl关闭.TabIndex = 29;
            this.pl关闭.Click += new System.EventHandler(this.pl关闭_Click);
            // 
            // pl最小化
            // 
            this.pl最小化.BackColor = System.Drawing.Color.Transparent;
            this.pl最小化.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_24;
            this.pl最小化.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl最小化.Location = new System.Drawing.Point(1132, 2);
            this.pl最小化.Margin = new System.Windows.Forms.Padding(2);
            this.pl最小化.Name = "pl最小化";
            this.pl最小化.Size = new System.Drawing.Size(54, 48);
            this.pl最小化.TabIndex = 28;
            this.pl最小化.Click += new System.EventHandler(this.pl最小化_Click);
            // 
            // pl金属浴
            // 
            this.pl金属浴.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_16;
            this.pl金属浴.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Zoom;
            this.pl金属浴.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl金属浴.Location = new System.Drawing.Point(414, 180);
            this.pl金属浴.Margin = new System.Windows.Forms.Padding(2);
            this.pl金属浴.Name = "pl金属浴";
            this.pl金属浴.Size = new System.Drawing.Size(78, 182);
            this.pl金属浴.TabIndex = 37;
            this.pl金属浴.Click += new System.EventHandler(this.pl金属浴_Click);
            // 
            // Frm主界面
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.Font = new System.Drawing.Font("微软雅黑", 13.8F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Icon = ((System.Drawing.Icon)(resources.GetObject("$this.Icon")));
            this.Margin = new System.Windows.Forms.Padding(2);
            this.MaximizeBox = false;
            this.MinimizeBox = false;
            this.Name = "Frm主界面";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "自动化CV测试平台";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.ResumeLayout(false);

        }

        #endregion
        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl最小化;
        private System.Windows.Forms.Panel pl关闭;
        private System.Windows.Forms.Panel pl粉桶架;
        private System.Windows.Forms.Panel panel5;
        private System.Windows.Forms.Label lb时间;
        private System.Windows.Forms.Panel pl滑台;
        private System.Windows.Forms.Panel pl机械臂;
        private System.Windows.Forms.Panel pl固体加样仪;
        private System.Windows.Forms.Panel pl单工位移液模组;
        private System.Windows.Forms.Panel pl金属浴;
        private System.Windows.Forms.Panel pl系统设置;
        private System.Windows.Forms.Timer tim时间;
        private System.Windows.Forms.Panel pl三工位移液模组;
        private System.Windows.Forms.Label lb连接状态;
        private System.Windows.Forms.Button bt_开始;
        private System.Windows.Forms.Button bt_复位;
        private System.Windows.Forms.Button button1;
        private System.Windows.Forms.Label label9;
        private System.Windows.Forms.TextBox te粉桶;
        private System.Windows.Forms.Label label10;
        private System.Windows.Forms.TextBox te样粉;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.TextBox tb金属域间隔;
        private System.Windows.Forms.Button button2;
        private System.Windows.Forms.Button button3;
    }
}

