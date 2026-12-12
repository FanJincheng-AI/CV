using System.Collections.Generic;

namespace 自动化CV测试平台
{
    internal class 样粉瓶点位控制类
    {
        public enum 点位组 { 左组, 右组 }

        public enum 点位状态
        {
            未处理,
            处理中,
            处理完
        }

        private 点位状态[,] 左组 = new 点位状态[5, 5];
        private 点位状态[,] 右组 = new 点位状态[5, 5];

        public 样粉瓶点位控制类()
        {
            ResetAll(); // 全部初始化为未处理
        }

        public void Set(点位组 group, int row, int col, 点位状态 value)
        {
            if (!IsValid(row, col)) return;

            if (group == 点位组.左组)
                左组[row, col] = value;
            else
                右组[row, col] = value;
        }

        public 点位状态 Get(点位组 group, int row, int col)
        {
            if (!IsValid(row, col)) return 点位状态.未处理;

            return group == 点位组.左组 ? 左组[row, col] : 右组[row, col];
        }

        public List<(int row, int col, string groupName)> FindAllBy状态(点位组 group, 点位状态 状态)
        {
            var result = new List<(int row, int col, string groupName)>();
            var target = group == 点位组.左组 ? 左组 : 右组;
            string groupName = group == 点位组.左组 ? "左" : "右";

            for (int row = 0; row < 5; row++)
            {
                for (int col = 0; col < 5; col++)
                {
                    if (target[row, col] == 状态)
                    {
                        result.Add((row, col, groupName)); // 不再加 colOffset
                    }
                }
            }

            return result;
        }


        public (int row, int col, string groupName)? FindFirstBy状态(点位状态 状态)
        {
            // 查找左组
            for (int row = 0; row < 5; row++)
            {
                for (int col = 0; col < 5; col++)
                {
                    if (左组[row, col] == 状态)
                    {
                        return (row, col, "左");
                    }
                }
            }

            // 查找右组
            for (int row = 0; row < 5; row++)
            {
                for (int col = 0; col < 5; col++)
                {
                    if (右组[row, col] == 状态)
                    {
                        return (row, col, "右");
                    }
                }
            }

            return null;
        }


        public int Count状态(点位组 group, 点位状态 状态)
        {
            int count = 0;
            var target = group == 点位组.左组 ? 左组 : 右组;

            for (int row = 0; row < 5; row++)
                for (int col = 0; col < 5; col++)
                    if (target[row, col] == 状态)
                        count++;

            return count;
        }

        public void Reset(点位组 group)
        {
            var target = group == 点位组.左组 ? 左组 : 右组;

            for (int row = 0; row < 5; row++)
                for (int col = 0; col < 5; col++)
                    target[row, col] = 点位状态.未处理;
        }

        public void ResetAll()
        {
            Reset(点位组.左组);
            Reset(点位组.右组);
        }

        private bool IsValid(int row, int col)
        {
            return row >= 0 && row < 5 && col >= 0 && col < 5;
        }
    }
}
