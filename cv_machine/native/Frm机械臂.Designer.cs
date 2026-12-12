namespace 自动化CV测试平台
{
    partial class Frm机械臂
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
            this.panel1 = new System.Windows.Forms.Panel();
            this.pl设置 = new System.Windows.Forms.Panel();
            this.bt粉桶架点位配置界面 = new System.Windows.Forms.Button();
            this.bt样粉瓶与粉桶架 = new System.Windows.Forms.Button();
            this.bt其他 = new System.Windows.Forms.Button();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.panel1.SuspendLayout();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.pl设置);
            this.panel1.Controls.Add(this.bt粉桶架点位配置界面);
            this.panel1.Controls.Add(this.bt样粉瓶与粉桶架);
            this.panel1.Controls.Add(this.bt其他);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Margin = new System.Windows.Forms.Padding(2);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 27;
            // 
            // pl设置
            // 
            this.pl设置.BackColor = System.Drawing.Color.Transparent;
            this.pl设置.Location = new System.Drawing.Point(121, 35);
            this.pl设置.Name = "pl设置";
            this.pl设置.Size = new System.Drawing.Size(1105, 520);
            this.pl设置.TabIndex = 57;
            // 
            // bt粉桶架点位配置界面
            // 
            this.bt粉桶架点位配置界面.Location = new System.Drawing.Point(725, 561);
            this.bt粉桶架点位配置界面.Name = "bt粉桶架点位配置界面";
            this.bt粉桶架点位配置界面.Size = new System.Drawing.Size(193, 41);
            this.bt粉桶架点位配置界面.TabIndex = 56;
            this.bt粉桶架点位配置界面.Text = "粉桶架点位配置界面";
            this.bt粉桶架点位配置界面.UseVisualStyleBackColor = true;
            this.bt粉桶架点位配置界面.Click += new System.EventHandler(this.bt粉桶架点位配置界面_Click);
            // 
            // bt样粉瓶与粉桶架
            // 
            this.bt样粉瓶与粉桶架.Location = new System.Drawing.Point(924, 561);
            this.bt样粉瓶与粉桶架.Name = "bt样粉瓶与粉桶架";
            this.bt样粉瓶与粉桶架.Size = new System.Drawing.Size(193, 41);
            this.bt样粉瓶与粉桶架.TabIndex = 56;
            this.bt样粉瓶与粉桶架.Text = "样品瓶与粉桶架";
            this.bt样粉瓶与粉桶架.UseVisualStyleBackColor = true;
            this.bt样粉瓶与粉桶架.Click += new System.EventHandler(this.bt样粉瓶与粉桶架_Click);
            // 
            // bt其他
            // 
            this.bt其他.Location = new System.Drawing.Point(1123, 561);
            this.bt其他.Name = "bt其他";
            this.bt其他.Size = new System.Drawing.Size(134, 41);
            this.bt其他.TabIndex = 55;
            this.bt其他.Text = "其他";
            this.bt其他.UseVisualStyleBackColor = true;
            this.bt其他.Click += new System.EventHandler(this.bt其他_Click);
            // 
            // pl返回
            // 
            this.pl返回.BackColor = System.Drawing.Color.Transparent;
            this.pl返回.BackgroundImage = global::自动化CV测试平台.Properties.Resources.image_1x;
            this.pl返回.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pl返回.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl返回.Location = new System.Drawing.Point(12, 12);
            this.pl返回.Margin = new System.Windows.Forms.Padding(2);
            this.pl返回.Name = "pl返回";
            this.pl返回.Size = new System.Drawing.Size(78, 65);
            this.pl返回.TabIndex = 27;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // Frm机械臂
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.Font = new System.Drawing.Font("微软雅黑", 13.8F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Margin = new System.Windows.Forms.Padding(2);
            this.MaximizeBox = false;
            this.MinimizeBox = false;
            this.Name = "Frm机械臂";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "机械臂";
            this.panel1.ResumeLayout(false);
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.Button bt其他;
        private System.Windows.Forms.Panel pl设置;
        private System.Windows.Forms.Button bt样粉瓶与粉桶架;
        private System.Windows.Forms.Button bt粉桶架点位配置界面;
    }
}