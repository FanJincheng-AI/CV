namespace 自动化CV测试平台
{
    partial class 批量处理队列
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
            System.ComponentModel.ComponentResourceManager resources = new System.ComponentModel.ComponentResourceManager(typeof(批量处理队列));
            this.panel1 = new System.Windows.Forms.Panel();
            this.pl返回 = new System.Windows.Forms.Panel();
            this.label1 = new System.Windows.Forms.Label();
            this.panel2 = new System.Windows.Forms.Panel();
            this.dg队列 = new System.Windows.Forms.DataGridView();
            this.编号 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.空瓶位置 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.粉桶位置 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.固体加样质量 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.加液体积 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.操作 = new System.Windows.Forms.DataGridViewButtonColumn();
            this.移动 = new System.Windows.Forms.DataGridViewButtonColumn();
            this.panel3 = new System.Windows.Forms.Panel();
            this.bt导入队列 = new System.Windows.Forms.Button();
            this.bt添加样品 = new System.Windows.Forms.Button();
            this.bt保存 = new System.Windows.Forms.Button();
            this.bt开始测试 = new System.Windows.Forms.Button();
            this.绑定队列数据 = new System.Windows.Forms.Timer(this.components);
            this.panel1.SuspendLayout();
            this.panel2.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.dg队列)).BeginInit();
            this.panel3.SuspendLayout();
            this.SuspendLayout();
            // 
            // panel1
            // 
            this.panel1.Controls.Add(this.pl返回);
            this.panel1.Controls.Add(this.label1);
            this.panel1.Dock = System.Windows.Forms.DockStyle.Top;
            this.panel1.Location = new System.Drawing.Point(0, 0);
            this.panel1.Name = "panel1";
            this.panel1.Size = new System.Drawing.Size(1054, 39);
            this.panel1.TabIndex = 0;
            this.panel1.MouseDown += new System.Windows.Forms.MouseEventHandler(this.鼠标按下);
            // 
            // pl返回
            // 
            this.pl返回.BackColor = System.Drawing.Color.Transparent;
            this.pl返回.BackgroundImage = ((System.Drawing.Image)(resources.GetObject("pl返回.BackgroundImage")));
            this.pl返回.BackgroundImageLayout = System.Windows.Forms.ImageLayout.Stretch;
            this.pl返回.Cursor = System.Windows.Forms.Cursors.Hand;
            this.pl返回.Location = new System.Drawing.Point(0, 0);
            this.pl返回.Margin = new System.Windows.Forms.Padding(2);
            this.pl返回.Name = "pl返回";
            this.pl返回.Size = new System.Drawing.Size(44, 39);
            this.pl返回.TabIndex = 31;
            this.pl返回.Click += new System.EventHandler(this.pl返回_Click);
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.label1.Location = new System.Drawing.Point(459, 9);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(129, 20);
            this.label1.TabIndex = 0;
            this.label1.Text = "批量处理队列";
            // 
            // panel2
            // 
            this.panel2.Controls.Add(this.dg队列);
            this.panel2.Dock = System.Windows.Forms.DockStyle.Top;
            this.panel2.Location = new System.Drawing.Point(0, 39);
            this.panel2.Name = "panel2";
            this.panel2.Size = new System.Drawing.Size(1054, 485);
            this.panel2.TabIndex = 1;
            // 
            // dg队列
            // 
            this.dg队列.AllowUserToAddRows = false;
            this.dg队列.AllowUserToDeleteRows = false;
            this.dg队列.AllowUserToResizeColumns = false;
            this.dg队列.AllowUserToResizeRows = false;
            this.dg队列.AutoSizeColumnsMode = System.Windows.Forms.DataGridViewAutoSizeColumnsMode.Fill;
            this.dg队列.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.dg队列.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.编号,
            this.空瓶位置,
            this.粉桶位置,
            this.固体加样质量,
            this.加液体积,
            this.操作,
            this.移动});
            this.dg队列.Dock = System.Windows.Forms.DockStyle.Fill;
            this.dg队列.Location = new System.Drawing.Point(0, 0);
            this.dg队列.MultiSelect = false;
            this.dg队列.Name = "dg队列";
            this.dg队列.RowHeadersVisible = false;
            this.dg队列.RowHeadersWidth = 51;
            this.dg队列.RowTemplate.Height = 27;
            this.dg队列.Size = new System.Drawing.Size(1054, 485);
            this.dg队列.TabIndex = 0;
            this.dg队列.CellMouseClick += new System.Windows.Forms.DataGridViewCellMouseEventHandler(this.dg队列_CellMouseClick);
            this.dg队列.CellPainting += new System.Windows.Forms.DataGridViewCellPaintingEventHandler(this.dg队列_CellPainting);
            // 
            // 编号
            // 
            this.编号.HeaderText = "编号";
            this.编号.MinimumWidth = 6;
            this.编号.Name = "编号";
            // 
            // 空瓶位置
            // 
            this.空瓶位置.HeaderText = "空瓶位置";
            this.空瓶位置.MinimumWidth = 6;
            this.空瓶位置.Name = "空瓶位置";
            // 
            // 粉桶位置
            // 
            this.粉桶位置.HeaderText = "粉桶位置";
            this.粉桶位置.MinimumWidth = 6;
            this.粉桶位置.Name = "粉桶位置";
            // 
            // 固体加样质量
            // 
            this.固体加样质量.HeaderText = "固体质量/mg";
            this.固体加样质量.MinimumWidth = 6;
            this.固体加样质量.Name = "固体加样质量";
            // 
            // 加液体积
            // 
            this.加液体积.HeaderText = "加液体积/mL";
            this.加液体积.MinimumWidth = 6;
            this.加液体积.Name = "加液体积";
            // 
            // 操作
            // 
            this.操作.HeaderText = "操作";
            this.操作.MinimumWidth = 6;
            this.操作.Name = "操作";
            this.操作.Resizable = System.Windows.Forms.DataGridViewTriState.False;
            this.操作.Text = "删除";
            this.操作.UseColumnTextForButtonValue = true;
            // 
            // 移动
            // 
            this.移动.HeaderText = "移动";
            this.移动.MinimumWidth = 6;
            this.移动.Name = "移动";
            // 
            // panel3
            // 
            this.panel3.Controls.Add(this.bt导入队列);
            this.panel3.Controls.Add(this.bt添加样品);
            this.panel3.Controls.Add(this.bt保存);
            this.panel3.Controls.Add(this.bt开始测试);
            this.panel3.Dock = System.Windows.Forms.DockStyle.Fill;
            this.panel3.Location = new System.Drawing.Point(0, 524);
            this.panel3.Name = "panel3";
            this.panel3.Size = new System.Drawing.Size(1054, 53);
            this.panel3.TabIndex = 2;
            // 
            // bt导入队列
            // 
            this.bt导入队列.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.bt导入队列.Location = new System.Drawing.Point(596, 6);
            this.bt导入队列.Name = "bt导入队列";
            this.bt导入队列.Size = new System.Drawing.Size(107, 44);
            this.bt导入队列.TabIndex = 3;
            this.bt导入队列.Text = "导入队列";
            this.bt导入队列.UseVisualStyleBackColor = true;
            this.bt导入队列.Click += new System.EventHandler(this.bt导入队列_Click);
            // 
            // bt添加样品
            // 
            this.bt添加样品.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.bt添加样品.Location = new System.Drawing.Point(709, 6);
            this.bt添加样品.Name = "bt添加样品";
            this.bt添加样品.Size = new System.Drawing.Size(107, 44);
            this.bt添加样品.TabIndex = 2;
            this.bt添加样品.Text = "添加样品";
            this.bt添加样品.UseVisualStyleBackColor = true;
            this.bt添加样品.Click += new System.EventHandler(this.bt添加样品_Click);
            // 
            // bt保存
            // 
            this.bt保存.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.bt保存.Location = new System.Drawing.Point(822, 6);
            this.bt保存.Name = "bt保存";
            this.bt保存.Size = new System.Drawing.Size(107, 44);
            this.bt保存.TabIndex = 1;
            this.bt保存.Text = "保存";
            this.bt保存.UseVisualStyleBackColor = true;
            this.bt保存.Click += new System.EventHandler(this.bt保存_Click);
            // 
            // bt开始测试
            // 
            this.bt开始测试.Font = new System.Drawing.Font("宋体", 12F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(134)));
            this.bt开始测试.Location = new System.Drawing.Point(935, 6);
            this.bt开始测试.Name = "bt开始测试";
            this.bt开始测试.Size = new System.Drawing.Size(107, 44);
            this.bt开始测试.TabIndex = 0;
            this.bt开始测试.Text = "开始测试";
            this.bt开始测试.UseVisualStyleBackColor = true;
            this.bt开始测试.Click += new System.EventHandler(this.bt开始测试_Click);
            // 
            // 绑定队列数据
            // 
            this.绑定队列数据.Enabled = true;
            this.绑定队列数据.Interval = 500;
            this.绑定队列数据.Tick += new System.EventHandler(this.绑定队列数据_Tick);
            // 
            // 批量处理队列
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(120F, 120F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Dpi;
            this.ClientSize = new System.Drawing.Size(1054, 577);
            this.Controls.Add(this.panel3);
            this.Controls.Add(this.panel2);
            this.Controls.Add(this.panel1);
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.None;
            this.Name = "批量处理队列";
            this.Text = "批量处理队列";
            this.panel1.ResumeLayout(false);
            this.panel1.PerformLayout();
            this.panel2.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.dg队列)).EndInit();
            this.panel3.ResumeLayout(false);
            this.ResumeLayout(false);

        }

        #endregion

        private System.Windows.Forms.Panel panel1;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.Panel panel2;
        private System.Windows.Forms.DataGridView dg队列;
        private System.Windows.Forms.Panel panel3;
        private System.Windows.Forms.Button bt导入队列;
        private System.Windows.Forms.Button bt添加样品;
        private System.Windows.Forms.Button bt保存;
        private System.Windows.Forms.Button bt开始测试;
        private System.Windows.Forms.Panel pl返回;
        private System.Windows.Forms.Timer 绑定队列数据;
        private System.Windows.Forms.DataGridViewTextBoxColumn 编号;
        private System.Windows.Forms.DataGridViewTextBoxColumn 空瓶位置;
        private System.Windows.Forms.DataGridViewTextBoxColumn 粉桶位置;
        private System.Windows.Forms.DataGridViewTextBoxColumn 固体加样质量;
        private System.Windows.Forms.DataGridViewTextBoxColumn 加液体积;
        private System.Windows.Forms.DataGridViewButtonColumn 操作;
        private System.Windows.Forms.DataGridViewButtonColumn 移动;
    }
}