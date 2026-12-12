namespace 自动化CV测试平台
{
    partial class Frm分析仪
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
            System.Windows.Forms.DataVisualization.Charting.ChartArea chartArea1 = new System.Windows.Forms.DataVisualization.Charting.ChartArea();
            System.Windows.Forms.DataVisualization.Charting.Legend legend1 = new System.Windows.Forms.DataVisualization.Charting.Legend();
            System.Windows.Forms.DataVisualization.Charting.Series series1 = new System.Windows.Forms.DataVisualization.Charting.Series();
            System.Windows.Forms.DataVisualization.Charting.Title title1 = new System.Windows.Forms.DataVisualization.Charting.Title();
            this.panel1 = new System.Windows.Forms.Panel();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.cmb号机列表 = new System.Windows.Forms.ComboBox();
            this.label1 = new System.Windows.Forms.Label();
            this.bt连接 = new System.Windows.Forms.Button();
            this.bt打开 = new System.Windows.Forms.Button();
            this.ch折线图 = new System.Windows.Forms.DataVisualization.Charting.Chart();
            this.bt检测 = new System.Windows.Forms.Button();
            this.bt保存 = new System.Windows.Forms.Button();
            this.panel1.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.ch折线图)).BeginInit();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.cmb号机列表);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.bt连接);
            this.panel1.Controls.Add(this.bt打开);
            this.panel1.Controls.Add(this.ch折线图);
            this.panel1.Controls.Add(this.bt检测);
            this.panel1.Controls.Add(this.bt保存);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 0;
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
            this.pl返回.TabIndex = 125;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // cmb号机列表
            // 
            this.cmb号机列表.DropDownStyle = System.Windows.Forms.ComboBoxStyle.DropDownList;
            this.cmb号机列表.FormattingEnabled = true;
            this.cmb号机列表.Items.AddRange(new object[] {
            "1号机"});
            this.cmb号机列表.Location = new System.Drawing.Point(851, 474);
            this.cmb号机列表.Margin = new System.Windows.Forms.Padding(4);
            this.cmb号机列表.Name = "cmb号机列表";
            this.cmb号机列表.Size = new System.Drawing.Size(143, 28);
            this.cmb号机列表.TabIndex = 55;
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(746, 478);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(99, 20);
            this.label1.TabIndex = 54;
            this.label1.Text = "选择号机:";
            // 
            // bt连接
            // 
            this.bt连接.Location = new System.Drawing.Point(747, 524);
            this.bt连接.Name = "bt连接";
            this.bt连接.Size = new System.Drawing.Size(111, 37);
            this.bt连接.TabIndex = 53;
            this.bt连接.Text = "连接设备";
            this.bt连接.UseVisualStyleBackColor = true;
            this.bt连接.Click += new System.EventHandler(this.bt连接_Click);
            // 
            // bt打开
            // 
            this.bt打开.Location = new System.Drawing.Point(864, 524);
            this.bt打开.Name = "bt打开";
            this.bt打开.Size = new System.Drawing.Size(111, 37);
            this.bt打开.TabIndex = 52;
            this.bt打开.Text = "打开文件";
            this.bt打开.UseVisualStyleBackColor = true;
            this.bt打开.Click += new System.EventHandler(this.bt打开_Click);
            // 
            // ch折线图
            // 
            chartArea1.AxisX.Interval = 500D;
            chartArea1.AxisX.IntervalOffset = -4D;
            chartArea1.AxisX.Title = "E (mV)";
            chartArea1.AxisY.Title = "I (μA)";
            chartArea1.Name = "ChartArea1";
            this.ch折线图.ChartAreas.Add(chartArea1);
            legend1.Name = "Legend1";
            this.ch折线图.Legends.Add(legend1);
            this.ch折线图.Location = new System.Drawing.Point(173, 65);
            this.ch折线图.Name = "ch折线图";
            this.ch折线图.Palette = System.Windows.Forms.DataVisualization.Charting.ChartColorPalette.Bright;
            series1.ChartArea = "ChartArea1";
            series1.ChartType = System.Windows.Forms.DataVisualization.Charting.SeriesChartType.Spline;
            series1.Legend = "Legend1";
            series1.Name = "Series1";
            this.ch折线图.Series.Add(series1);
            this.ch折线图.Size = new System.Drawing.Size(933, 381);
            this.ch折线图.TabIndex = 49;
            title1.BorderColor = System.Drawing.Color.White;
            title1.Font = new System.Drawing.Font("宋体", 12F);
            title1.Name = "标题";
            title1.Text = "曲线图";
            this.ch折线图.Titles.Add(title1);
            // 
            // bt检测
            // 
            this.bt检测.Location = new System.Drawing.Point(981, 524);
            this.bt检测.Name = "bt检测";
            this.bt检测.Size = new System.Drawing.Size(111, 37);
            this.bt检测.TabIndex = 47;
            this.bt检测.Text = "开始检测";
            this.bt检测.UseVisualStyleBackColor = true;
            this.bt检测.Click += new System.EventHandler(this.bt检测_Click);
            // 
            // bt保存
            // 
            this.bt保存.Location = new System.Drawing.Point(1098, 524);
            this.bt保存.Name = "bt保存";
            this.bt保存.Size = new System.Drawing.Size(111, 37);
            this.bt保存.TabIndex = 46;
            this.bt保存.Text = "保存";
            this.bt保存.UseVisualStyleBackColor = true;
            this.bt保存.Click += new System.EventHandler(this.bt保存_Click);
            // 
            // Frm分析仪
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Name = "Frm分析仪";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "Frm分析仪";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            ((System.ComponentModel.ISupportInitialize)(this.ch折线图)).EndInit();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.DataVisualization.Charting.Chart ch折线图;
        private System.Windows.Forms.Button bt检测;
        private System.Windows.Forms.Button bt保存;
        private System.Windows.Forms.Button bt打开;
        private System.Windows.Forms.Button bt连接;
        private System.Windows.Forms.ComboBox cmb号机列表;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.Panel pl返回;
    }
}