namespace 自动化CV测试平台
{
    partial class Frm滑台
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
            this.button1 = new System.Windows.Forms.Button();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.bt_位置设置 = new System.Windows.Forms.Button();
            this.label9 = new System.Windows.Forms.Label();
            this.label12 = new System.Windows.Forms.Label();
            this.la_电机速度 = new System.Windows.Forms.Label();
            this.te_圈数 = new System.Windows.Forms.TextBox();
            this.ti_实时数据 = new System.Windows.Forms.Timer(this.components);
            this.label1 = new System.Windows.Forms.Label();
            this.tb脉冲 = new System.Windows.Forms.TextBox();
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.tb脉冲);
            this.panel1.Controls.Add(this.button1);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.bt_位置设置);
            this.panel1.Controls.Add(this.label9);
            this.panel1.Controls.Add(this.label12);
            this.panel1.Controls.Add(this.la_电机速度);
            this.panel1.Controls.Add(this.te_圈数);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(4);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 0;
            // 
            // button1
            // 
            this.button1.Location = new System.Drawing.Point(752, 275);
            this.button1.Margin = new System.Windows.Forms.Padding(2);
            this.button1.Name = "button1";
            this.button1.Size = new System.Drawing.Size(105, 40);
            this.button1.TabIndex = 95;
            this.button1.Text = "回原点";
            this.button1.UseVisualStyleBackColor = true;
            this.button1.Click += new System.EventHandler(this.bt_回原点_Click);
            // 
            // pl返回
            // 
            this.pl返回.BackColor = System.Drawing.Color.Transparent;
            this.pl返回.BackgroundImage = global::自动化CV测试平台.Properties.Resources.image_1x;
            this.pl返回.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pl返回.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl返回.Location = new System.Drawing.Point(31, 31);
            this.pl返回.Margin = new System.Windows.Forms.Padding(2);
            this.pl返回.Name = "pl返回";
            this.pl返回.Size = new System.Drawing.Size(78, 65);
            this.pl返回.TabIndex = 32;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // bt_位置设置
            // 
            this.bt_位置设置.Location = new System.Drawing.Point(654, 275);
            this.bt_位置设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_位置设置.Name = "bt_位置设置";
            this.bt_位置设置.Size = new System.Drawing.Size(94, 40);
            this.bt_位置设置.TabIndex = 94;
            this.bt_位置设置.Text = "设置";
            this.bt_位置设置.UseVisualStyleBackColor = true;
            this.bt_位置设置.Click += new System.EventHandler(this.bt_设备位置1_Click);
            // 
            // label9
            // 
            this.label9.AutoSize = true;
            this.label9.BackColor = System.Drawing.Color.Transparent;
            this.label9.ForeColor = System.Drawing.Color.White;
            this.label9.Location = new System.Drawing.Point(369, 279);
            this.label9.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label9.Name = "label9";
            this.label9.Size = new System.Drawing.Size(110, 31);
            this.label9.TabIndex = 88;
            this.label9.Text = "设置位置";
            // 
            // label12
            // 
            this.label12.AutoSize = true;
            this.label12.BackColor = System.Drawing.Color.Transparent;
            this.label12.ForeColor = System.Drawing.Color.White;
            this.label12.Location = new System.Drawing.Point(612, 279);
            this.label12.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label12.Name = "label12";
            this.label12.Size = new System.Drawing.Size(38, 31);
            this.label12.TabIndex = 93;
            this.label12.Text = "圈";
            // 
            // la_电机速度
            // 
            this.la_电机速度.AutoSize = true;
            this.la_电机速度.BackColor = System.Drawing.Color.Transparent;
            this.la_电机速度.ForeColor = System.Drawing.Color.White;
            this.la_电机速度.Location = new System.Drawing.Point(861, 280);
            this.la_电机速度.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_电机速度.Name = "la_电机速度";
            this.la_电机速度.Size = new System.Drawing.Size(130, 31);
            this.la_电机速度.TabIndex = 86;
            this.la_电机速度.Text = "电机速度:0";
            // 
            // te_圈数
            // 
            this.te_圈数.Location = new System.Drawing.Point(498, 275);
            this.te_圈数.Margin = new System.Windows.Forms.Padding(2);
            this.te_圈数.Name = "te_圈数";
            this.te_圈数.Size = new System.Drawing.Size(108, 39);
            this.te_圈数.TabIndex = 89;
            this.te_圈数.Text = "0";
            // 
            // ti_实时数据
            // 
            this.ti_实时数据.Enabled = true;
            this.ti_实时数据.Interval = 500;
            this.ti_实时数据.Tick += new System.EventHandler(this.ti_实时数据_Tick);
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(369, 327);
            this.label1.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(110, 31);
            this.label1.TabIndex = 96;
            this.label1.Text = "圈内脉冲";
            // 
            // tb脉冲
            // 
            this.tb脉冲.Location = new System.Drawing.Point(498, 323);
            this.tb脉冲.Margin = new System.Windows.Forms.Padding(2);
            this.tb脉冲.Name = "tb脉冲";
            this.tb脉冲.Size = new System.Drawing.Size(108, 39);
            this.tb脉冲.TabIndex = 97;
            this.tb脉冲.Text = "0";
            // 
            // Frm滑台
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.DoubleBuffered = true;
            this.Font = new System.Drawing.Font("微软雅黑", 14.25F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Margin = new System.Windows.Forms.Padding(2);
            this.MaximizeBox = false;
            this.MinimizeBox = false;
            this.Name = "Frm滑台";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "滑台";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.Button bt_位置设置;
        private System.Windows.Forms.Label label9;
        private System.Windows.Forms.Label label12;
        private System.Windows.Forms.Label la_电机速度;
        private System.Windows.Forms.TextBox te_圈数;
        private System.Windows.Forms.Button button1;
        private System.Windows.Forms.Timer ti_实时数据;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.TextBox tb脉冲;
    }
}