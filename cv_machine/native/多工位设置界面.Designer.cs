namespace 自动化CV测试平台
{
    partial class 多工位设置界面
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

        #region 组件设计器生成的代码

        /// <summary> 
        /// 设计器支持所需的方法 - 不要修改
        /// 使用代码编辑器修改此方法的内容。
        /// </summary>
        private void InitializeComponent()
        {
            System.ComponentModel.ComponentResourceManager resources = new System.ComponentModel.ComponentResourceManager(typeof(多工位设置界面));
            this.tb_液量 = new System.Windows.Forms.TextBox();
            this.bt删除 = new System.Windows.Forms.Button();
            this.label4 = new System.Windows.Forms.Label();
            this.label3 = new System.Windows.Forms.Label();
            this.label2 = new System.Windows.Forms.Label();
            this.tb_抽孔位 = new System.Windows.Forms.TextBox();
            this.tb_排孔位 = new System.Windows.Forms.TextBox();
            this.label1 = new System.Windows.Forms.Label();
            this.tb角度 = new System.Windows.Forms.TextBox();
            this.label5 = new System.Windows.Forms.Label();
            this.tb步数 = new System.Windows.Forms.TextBox();
            this.label6 = new System.Windows.Forms.Label();
            this.cb是否移动 = new System.Windows.Forms.CheckBox();
            this.SuspendLayout();
            // 
            // tb_液量
            // 
            resources.ApplyResources(this.tb_液量, "tb_液量");
            this.tb_液量.Name = "tb_液量";
            // 
            // bt删除
            // 
            resources.ApplyResources(this.bt删除, "bt删除");
            this.bt删除.ForeColor = System.Drawing.Color.Black;
            this.bt删除.Name = "bt删除";
            this.bt删除.UseVisualStyleBackColor = true;
            this.bt删除.Click += new System.EventHandler(this.bt删除_Click);
            // 
            // label4
            // 
            resources.ApplyResources(this.label4, "label4");
            this.label4.BackColor = System.Drawing.Color.Transparent;
            this.label4.ForeColor = System.Drawing.Color.White;
            this.label4.Name = "label4";
            // 
            // label3
            // 
            resources.ApplyResources(this.label3, "label3");
            this.label3.BackColor = System.Drawing.Color.Transparent;
            this.label3.ForeColor = System.Drawing.Color.White;
            this.label3.Name = "label3";
            // 
            // label2
            // 
            resources.ApplyResources(this.label2, "label2");
            this.label2.BackColor = System.Drawing.Color.Transparent;
            this.label2.ForeColor = System.Drawing.Color.White;
            this.label2.Name = "label2";
            // 
            // tb_抽孔位
            // 
            resources.ApplyResources(this.tb_抽孔位, "tb_抽孔位");
            this.tb_抽孔位.Name = "tb_抽孔位";
            // 
            // tb_排孔位
            // 
            resources.ApplyResources(this.tb_排孔位, "tb_排孔位");
            this.tb_排孔位.Name = "tb_排孔位";
            // 
            // label1
            // 
            resources.ApplyResources(this.label1, "label1");
            this.label1.BackColor = System.Drawing.Color.Transparent;
            this.label1.ForeColor = System.Drawing.Color.White;
            this.label1.Name = "label1";
            // 
            // tb角度
            // 
            resources.ApplyResources(this.tb角度, "tb角度");
            this.tb角度.Name = "tb角度";
            // 
            // label5
            // 
            resources.ApplyResources(this.label5, "label5");
            this.label5.BackColor = System.Drawing.Color.Transparent;
            this.label5.ForeColor = System.Drawing.Color.White;
            this.label5.Name = "label5";
            // 
            // tb步数
            // 
            resources.ApplyResources(this.tb步数, "tb步数");
            this.tb步数.Name = "tb步数";
            // 
            // label6
            // 
            resources.ApplyResources(this.label6, "label6");
            this.label6.BackColor = System.Drawing.Color.Transparent;
            this.label6.ForeColor = System.Drawing.Color.White;
            this.label6.Name = "label6";
            // 
            // cb是否移动
            // 
            resources.ApplyResources(this.cb是否移动, "cb是否移动");
            this.cb是否移动.Name = "cb是否移动";
            this.cb是否移动.UseVisualStyleBackColor = true;
            // 
            // 多工位设置界面
            // 
            resources.ApplyResources(this, "$this");
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.BackColor = System.Drawing.Color.DarkSeaGreen;
            this.Controls.Add(this.cb是否移动);
            this.Controls.Add(this.tb步数);
            this.Controls.Add(this.label6);
            this.Controls.Add(this.tb角度);
            this.Controls.Add(this.label5);
            this.Controls.Add(this.tb_排孔位);
            this.Controls.Add(this.label1);
            this.Controls.Add(this.tb_液量);
            this.Controls.Add(this.bt删除);
            this.Controls.Add(this.label4);
            this.Controls.Add(this.label3);
            this.Controls.Add(this.tb_抽孔位);
            this.Controls.Add(this.label2);
            this.Name = "多工位设置界面";
            this.ResumeLayout(false);
            this.PerformLayout();

        }

        #endregion

        private System.Windows.Forms.TextBox tb_液量;
        private System.Windows.Forms.Button bt删除;
        private System.Windows.Forms.Label label4;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.TextBox tb_抽孔位;
        private System.Windows.Forms.TextBox tb_排孔位;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.TextBox tb角度;
        private System.Windows.Forms.Label label5;
        private System.Windows.Forms.TextBox tb步数;
        private System.Windows.Forms.Label label6;
        private System.Windows.Forms.CheckBox cb是否移动;
    }
}
