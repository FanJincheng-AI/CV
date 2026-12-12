namespace 自动化CV测试平台
{
    internal class 金属域点位控制类
    {
        private bool[,] grid = new bool[3, 3];
        private string[,] descGrid = new string[3, 3];

        public void Set(int row, int col, bool value, string desc = null)
        {
            if (IsValid(row, col))
                grid[row, col] = value;
            if (desc != null)
                descGrid[row, col] = desc;
        }

        public bool Get(int row, int col)
        {
            return IsValid(row, col) ? grid[row, col] : false;
        }

        public string GetDescription(int row, int col)
        {
            return IsValid(row, col) ? descGrid[row, col] ?? "" : "";
        }

        public (int row, int col)? FindFirstFalse()
        {
            for (int row = 0; row < 3; row++)
            {
                for (int col = 0; col < 3; col++)
                {
                    if (!grid[row, col])
                        return (row, col);
                }
            }
            return null;
        }


        public (int row, int col)? FindFirstTrue()
        {
            for (int row = 0; row < 3; row++)
            {
                for (int col = 0; col < 3; col++)
                {
                    if (grid[row, col])
                        return (row, col);
                }
            }
            return null;
        }

        public int CountTrue()
        {
            int count = 0;
            for (int row = 0; row < 3; row++)
            {
                for (int col = 0; col < 3; col++)
                {
                    if (grid[row, col])
                        count++;
                }
            }
            return count;
        }

        public void Reset()
        {
            for (int row = 0; row < 3; row++)
                for (int col = 0; col < 3; col++)
                    grid[row, col] = false;
        }

        private bool IsValid(int row, int col)
        {
            return row >= 0 && row < 3 && col >= 0 && col < 3;
        }
    }
}
