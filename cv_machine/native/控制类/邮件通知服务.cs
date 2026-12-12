using System;
using System.Net;
using System.Net.Mail;
using System.Threading.Tasks;

namespace 自动化CV测试平台.控制类
{
    // 261126-codex修改：新增全系统异常暂停邮件通知，SMTP参数从cvconfig.ini读取。
    internal static class 邮件通知服务
    {
        public static async Task<bool> 发送视觉暂停通知Async(string 检查点, string 原因)
        {
            // 261126-codex修改：视觉通知复用统一异常暂停邮件实现。
            return await 发送异常暂停通知Async("视觉检查：" + 检查点, 原因);
        }

        // 261126-codex修改：任何由程序识别出的异常暂停统一发送邮件，不再局限于视觉检查。
        public static async Task<bool> 发送异常暂停通知Async(string 异常来源, string 原因)
        {
            string 收件人 = Setting.ReadItem("报警邮件收件人");
            if (string.IsNullOrWhiteSpace(收件人)) 收件人 = "3028280948@qq.com";

            string 主机 = Setting.ReadItem("SMTP服务器");
            if (string.IsNullOrWhiteSpace(主机)) 主机 = "smtp.qq.com";
            int 端口;
            if (!int.TryParse(Setting.ReadItem("SMTP端口"), out 端口)) 端口 = 587;
            string 发件人 = Setting.ReadItem("SMTP发件人");
            string 授权码 = Setting.ReadItem("SMTP授权码");
            bool 启用SSL = !string.Equals(Setting.ReadItem("SMTP启用SSL"), "false", StringComparison.OrdinalIgnoreCase);

            if (string.IsNullOrWhiteSpace(发件人) || string.IsNullOrWhiteSpace(授权码))
            {
                系统运行日志.警告("邮件", "异常暂停通知未发送", "未配置SMTP发件人或SMTP授权码");
                return false;
            }

            try
            {
                await Task.Run(() =>
                {
                    using (var message = new MailMessage())
                    using (var client = new SmtpClient(主机, 端口))
                    {
                        message.From = new MailAddress(发件人);
                        message.To.Add(收件人);
                        message.Subject = "自动化CV测试平台：异常暂停通知";
                        message.Body = $"时间：{DateTime.Now:yyyy-MM-dd HH:mm:ss}\r\n异常来源：{异常来源}\r\n暂停原因：{原因}\r\n请检查设备现场和程序日志，确认安全后再恢复流程。";
                        client.EnableSsl = 启用SSL;
                        client.UseDefaultCredentials = false;
                        client.Credentials = new NetworkCredential(发件人, 授权码);
                        client.Send(message);
                    }
                });
                系统运行日志.信息("邮件", "异常暂停通知", $"发送成功；收件人={收件人}；来源={异常来源}");
                return true;
            }
            catch (Exception ex)
            {
                系统运行日志.异常("邮件", "异常暂停通知发送失败", ex);
                return false;
            }
        }
    }
}
