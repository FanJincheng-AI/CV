namespace 自动化CV测试平台
{
    partial class Frm液路选择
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
            this.pl返回 = new System.Windows.Forms.Panel();
            this.bt_目标转速设置 = new System.Windows.Forms.Button();
            this.bt_目标温度设置 = new System.Windows.Forms.Button();
            this.label12 = new System.Windows.Forms.Label();
            this.tb_目标转速 = new System.Windows.Forms.TextBox();
            this.label10 = new System.Windows.Forms.Label();
            this.te_目标温度 = new System.Windows.Forms.TextBox();
            this.label9 = new System.Windows.Forms.Label();
            this.la_实际温度 = new System.Windows.Forms.Label();
            this.la_电机状态 = new System.Windows.Forms.Label();
            this.label11 = new System.Windows.Forms.Label();
            this.ti_实时数据 = new System.Windows.Forms.Timer(this.components);
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.bt_目标转速设置);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.bt_目标温度设置);
            this.panel1.Controls.Add(this.label9);
            this.panel1.Controls.Add(this.label12);
            this.panel1.Controls.Add(this.label11);
            this.panel1.Controls.Add(this.tb_目标转速);
            this.panel1.Controls.Add(this.la_电机状态);
            this.panel1.Controls.Add(this.label10);
            this.panel1.Controls.Add(this.la_实际温度);
            this.panel1.Controls.Add(this.te_目标温度);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(4, 4, 4, 4);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 35;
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
            // bt_目标转速设置
            // 
            this.bt_目标转速设置.Location = new System.Drawing.Point(643, 155);
            this.bt_目标转速设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_目标转速设置.Name = "bt_目标转速设置";
            this.bt_目标转速设置.Size = new System.Drawing.Size(82, 40);
            this.bt_目标转速设置.TabIndex = 95;
            this.bt_目标转速设置.Text = "设置";
            this.bt_目标转速设置.UseVisualStyleBackColor = true;
            this.bt_目标转速设置.Click += new System.EventHandler(this.bt_目标转速设置_Click);
            // 
            // bt_目标温度设置
            // 
            this.bt_目标温度设置.Location = new System.Drawing.Point(643, 85);
            this.bt_目标温度设置.Margin = new System.Windows.Forms.Padding(2);
            this.bt_目标温度设置.Name = "bt_目标温度设置";
            this.bt_目标温度设置.Size = new System.Drawing.Size(82, 40);
            this.bt_目标温度设置.TabIndex = 94;
            this.bt_目标温度设置.Text = "设置";
            this.bt_目标温度设置.UseVisualStyleBackColor = true;
            this.bt_目标温度设置.Click += new System.EventHandler(this.bt_目标温度设置_Click);
            // 
            // label12
            // 
            this.label12.AutoSize = true;
            this.label12.BackColor = System.Drawing.Color.Transparent;
            this.label12.ForeColor = System.Drawing.Color.White;
            this.label12.Location = new System.Drawing.Point(557, 91);
            this.label12.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label12.Name = "label12";
            this.label12.Size = new System.Drawing.Size(38, 31);
            this.label12.TabIndex = 93;
            this.label12.Text = "度";
            // 
            // tb_目标转速
            // 
            this.tb_目标转速.Location = new System.Drawing.Point(443, 157);
            this.tb_目标转速.Margin = new System.Windows.Forms.Padding(2);
            this.tb_目标转速.Name = "tb_目标转速";
            this.tb_目标转速.Size = new System.Drawing.Size(108, 39);
            this.tb_目标转速.TabIndex = 91;
            this.tb_目标转速.Text = "1000";
            // 
            // label10
            // 
            this.label10.AutoSize = true;
            this.label10.BackColor = System.Drawing.Color.Transparent;
            this.label10.ForeColor = System.Drawing.Color.White;
            this.label10.Location = new System.Drawing.Point(314, 161);
            this.label10.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label10.Name = "label10";
            this.label10.Size = new System.Drawing.Size(110, 31);
            this.label10.TabIndex = 90;
            this.label10.Text = "电机转速";
            // 
            // te_目标温度
            // 
            this.te_目标温度.Location = new System.Drawing.Point(443, 87);
            this.te_目标温度.Margin = new System.Windows.Forms.Padding(2);
            this.te_目标温度.Name = "te_目标温度";
            this.te_目标温度.Size = new System.Drawing.Size(108, 39);
            this.te_目标温度.TabIndex = 89;
            this.te_目标温度.Text = "150.00";
            // 
            // label9
            // 
            this.label9.AutoSize = true;
            this.label9.BackColor = System.Drawing.Color.Transparent;
            this.label9.ForeColor = System.Drawing.Color.White;
            this.label9.Location = new System.Drawing.Point(314, 91);
            this.label9.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label9.Name = "label9";
            this.label9.Size = new System.Drawing.Size(110, 31);
            this.label9.TabIndex = 88;
            this.label9.Text = "目标温度";
            // 
            // la_实际温度
            // 
            this.la_实际温度.AutoSize = true;
            this.la_实际温度.BackColor = System.Drawing.Color.Transparent;
            this.la_实际温度.ForeColor = System.Drawing.Color.White;
            this.la_实际温度.Location = new System.Drawing.Point(740, 160);
            this.la_实际温度.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_实际温度.Name = "la_实际温度";
            this.la_实际温度.Size = new System.Drawing.Size(210, 31);
            this.la_实际温度.TabIndex = 87;
            this.la_实际温度.Text = "实时温度150.00度";
            // 
            // la_电机状态
            // 
            this.la_电机状态.AutoSize = true;
            this.la_电机状态.BackColor = System.Drawing.Color.Transparent;
            this.la_电机状态.ForeColor = System.Drawing.Color.White;
            this.la_电机状态.Location = new System.Drawing.Point(740, 90);
            this.la_电机状态.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.la_电机状态.Name = "la_电机状态";
            this.la_电机状态.Size = new System.Drawing.Size(158, 31);
            this.la_电机状态.TabIndex = 86;
            this.la_电机状态.Text = "电机正在运行";
            // 
            // label11
            // 
            this.label11.AutoSize = true;
            this.label11.BackColor = System.Drawing.Color.Transparent;
            this.label11.ForeColor = System.Drawing.Color.White;
            this.label11.Location = new System.Drawing.Point(557, 161);
            this.label11.Margin = new System.Windows.Forms.Padding(2, 0, 2, 0);
            this.label11.Name = "label11";
            this.label11.Size = new System.Drawing.Size(60, 31);
            this.label11.TabIndex = 92;
            this.label11.Text = "rpm";
            // 
            // ti_实时数据
            // 
            this.ti_实时数据.Enabled = true;
            this.ti_实时数据.Interval = 500;
            this.ti_实时数据.Tick += new System.EventHandler(this.ti_实时数据_Tick);
            // 
            // Frm液路选择
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.Font = new System.Drawing.Font("微软雅黑", 14.25F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Margin = new System.Windows.Forms.Padding(4, 4, 4, 4);
            this.Name = "Frm液路选择";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "Frm液路选择";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.Button bt_目标转速设置;
        private System.Windows.Forms.Button bt_目标温度设置;
        private System.Windows.Forms.Label label9;
        private System.Windows.Forms.Label label12;
        private System.Windows.Forms.Label label11;
        private System.Windows.Forms.TextBox tb_目标转速;
        private System.Windows.Forms.Label la_电机状态;
        private System.Windows.Forms.Label label10;
        private System.Windows.Forms.Label la_实际温度;
        private System.Windows.Forms.TextBox te_目标温度;
        private System.Windows.Forms.Timer ti_实时数据;
    }
}