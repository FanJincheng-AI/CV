using System;
using System.IO;
using System.Windows.Forms;

namespace 自动化CV测试平台
{
    internal class Setting
    {
        static private string ConfigPath => Path.Combine(Application.StartupPath, "cvconfig.ini");

        static public string ReadItem(string item)
        {
            try
            {
                if (!File.Exists(ConfigPath))
                    return "";

                string[] setting = File.ReadAllLines(ConfigPath);

                foreach (string line in setting)
                {
                    if (line.Contains("="))
                    {
                        string[] parts = line.Split(new char[] { '=' }, 2);
                        string key = parts[0].Trim();
                        string value = parts[1].Trim();

                        if (key == item)
                        {
                            return value;
                        }
                    }
                }
            }
            catch (Exception)
            {
                // 可选：记录日志或提示
            }

            return "";
        }

        static public void WriteItem(string item, string value)
        {
            string[] setting = new string[0];

            try
            {
                if (File.Exists(ConfigPath))
                    setting = File.ReadAllLines(ConfigPath);
            }
            catch (Exception) { }

            try
            {
                bool found = false;
                for (int i = 0; i < setting.Length; i++)
                {
                    if (setting[i].Contains("="))
                    {
                        string[] parts = setting[i].Split(new char[] { '=' }, 2);
                        string key = parts[0].Trim();
                        if (key == item)
                        {
                            setting[i] = item + "=" + value;
                            found = true;
                            break;
                        }
                    }
                }

                if (found)
                {
                    File.WriteAllLines(ConfigPath, setting);
                }
                else
                {
                    File.AppendAllText(ConfigPath, item + "=" + value + Environment.NewLine);
                }
            }
            catch (Exception ex)
            {
                自动化CV测试平台.HumanUi.LocalNotice("写入配置失败：" + ex.Message);
            }
        }
    }
}
