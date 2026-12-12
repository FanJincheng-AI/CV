namespace 自动化CV测试平台
{
    partial class Frm样粉瓶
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
            System.ComponentModel.ComponentResourceManager resources = new System.ComponentModel.ComponentResourceManager(typeof(Frm样粉瓶));
            this.panel1 = new System.Windows.Forms.Panel();
            this.label1 = new System.Windows.Forms.Label();
            this.fp_左点位列表 = new System.Windows.Forms.FlowLayoutPanel();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.fp_右点位列表 = new System.Windows.Forms.FlowLayoutPanel();
            this.pictureBox1 = new System.Windows.Forms.PictureBox();
            this.panel1.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.pictureBox1)).BeginInit();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.切图_40;
            this.panel1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.panel1.Controls.Add(this.label1);
            this.panel1.Controls.Add(this.fp_左点位列表);
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.fp_右点位列表);
            this.panel1.Controls.Add(this.pictureBox1);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1269, 614);
            this.panel1.TabIndex = 0;
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.Font = new System.Drawing.Font("微软雅黑", 18F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Location = new System.Drawing.Point(547, 69);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(167, 39);
            this.label1.TabIndex = 113;
            this.label1.Text = "选择样品瓶";
            // 
            // fp_左点位列表
            // 
            this.fp_左点位列表.AutoScroll = true;
            this.fp_左点位列表.BackColor = System.Drawing.Color.FromArgb(((int)(((byte)(14)))), ((int)(((byte)(48)))), ((int)(((byte)(85)))));
            this.fp_左点位列表.Location = new System.Drawing.Point(237, 143);
            this.fp_左点位列表.Margin = new System.Windows.Forms.Padding(100);
            this.fp_左点位列表.Name = "fp_左点位列表";
            this.fp_左点位列表.Padding = new System.Windows.Forms.Padding(10);
            this.fp_左点位列表.Size = new System.Drawing.Size(398, 279);
            this.fp_左点位列表.TabIndex = 110;
            // 
            // pl返回
            // 
            this.pl返回.BackColor = System.Drawing.Color.Transparent;
            this.pl返回.BackgroundImage = ((System.Drawing.Image)(resources.GetObject("pl返回.BackgroundImage")));
            this.pl返回.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pl返回.Location = new System.Drawing.Point(31, 33);
            this.pl返回.Margin = new System.Windows.Forms.Padding(2);
            this.pl返回.Name = "pl返回";
            this.pl返回.Size = new System.Drawing.Size(78, 65);
            this.pl返回.TabIndex = 109;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // fp_右点位列表
            // 
            this.fp_右点位列表.AutoScroll = true;
            this.fp_右点位列表.BackColor = System.Drawing.Color.FromArgb(((int)(((byte)(14)))), ((int)(((byte)(48)))), ((int)(((byte)(85)))));
            this.fp_右点位列表.Location = new System.Drawing.Point(635, 143);
            this.fp_右点位列表.Margin = new System.Windows.Forms.Padding(100);
            this.fp_右点位列表.Name = "fp_右点位列表";
            this.fp_右点位列表.Padding = new System.Windows.Forms.Padding(10);
            this.fp_右点位列表.Size = new System.Drawing.Size(387, 279);
            this.fp_右点位列表.TabIndex = 111;
            // 
            // pictureBox1
            // 
            this.pictureBox1.BackColor = System.Drawing.Color.Transparent;
            this.pictureBox1.BackgroundImage = global::自动化CV测试平台.Properties.Resources.边框_1x1;
            this.pictureBox1.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pictureBox1.Location = new System.Drawing.Point(167, 111);
            this.pictureBox1.Name = "pictureBox1";
            this.pictureBox1.Size = new System.Drawing.Size(954, 331);
            this.pictureBox1.TabIndex = 112;
            this.pictureBox1.TabStop = false;
            // 
            // Frm样粉瓶
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.ClientSize = new System.Drawing.Size(1269, 614);
            this.Controls.Add(this.panel1);
            this.DoubleBuffered = true;
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Name = "Frm样粉瓶";
            this.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            this.Text = "Frm样粉瓶";
            this.Load += new System.EventHandler(this.Frm样粉瓶_Load);
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            ((System.ComponentModel.ISupportInitialize)(this.pictureBox1)).EndInit();
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.PictureBox pictureBox1;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.FlowLayoutPanel fp_左点位列表;
        private System.Windows.Forms.FlowLayoutPanel fp_右点位列表;
    }
}