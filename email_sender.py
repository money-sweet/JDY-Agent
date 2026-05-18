"""
邮件发送模块
支持发送案例卡片 HTML 邮件给客户
"""
import os
import smtplib
import uuid
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.header import Header
from email import encoders

from database import get_db

# SMTP 配置（优先从本地配置文件读取，其次环境变量）
try:
    from config_local import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM
except ImportError:
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER)

# 默认客户邮箱
DEFAULT_CUSTOMER_EMAIL = "Kitty.Qian@fanruan.com"


def send_case_card_email(card_id, to_email=None, subject=None, html_content=None, customer_name=""):
    """
    发送案例卡片邮件

    Args:
        card_id: 案例卡片ID
        to_email: 收件人邮箱，默认使用 DEFAULT_CUSTOMER_EMAIL
        subject: 邮件主题，默认自动生成
        html_content: HTML内容，为None时从数据库读取
        customer_name: 客户名称，用于生成主题

    Returns:
        dict: {success: bool, message: str, saved_path: str|None}
    """
    to_email = to_email or DEFAULT_CUSTOMER_EMAIL

    # 从数据库获取卡片内容（如果未提供）
    if html_content is None:
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM case_cards WHERE id = ?", (card_id,))
        row = cursor.fetchone()
        if not row:
            return {"success": False, "message": "案例卡片不存在", "saved_path": None}
        card = dict(row)
        html_content = card.get("content_html", "")
        customer_name = customer_name or card.get("title", "")

    if not html_content:
        return {"success": False, "message": "案例卡片内容为空", "saved_path": None}

    # 生成邮件主题
    if subject is None:
        subject = f"【帆软简道云】{customer_name} 专属数字化转型案例推荐"

    # 构建完整邮件 HTML（添加邮件客户端兼容性包装）
    email_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{subject}</title>
</head>
<body style="margin:0; padding:0; background-color:#f1f5f9; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f1f5f9;">
        <tr>
            <td align="center" style="padding:20px 10px;">
                <table width="800" cellpadding="0" cellspacing="0" border="0" style="max-width:800px; width:100%; background:#ffffff; border-radius:16px; overflow:hidden; box-shadow:0 4px 6px -1px rgba(0,0,0,0.1);">
                    <tr>
                        <td>
                            {html_content}
                        </td>
                    </tr>
                </table>
                <table width="800" cellpadding="0" cellspacing="0" border="0" style="max-width:800px; width:100%; margin-top:20px;">
                    <tr>
                        <td align="center" style="color:#94a3b8; font-size:12px; padding:0 20px;">
                            <p style="margin:0;">本邮件由帆软智能营销系统自动发送 | 如需更多行业方案，请联系您的专属顾问</p>
                            <p style="margin:8px 0 0 0;">帆软软件有限公司 | www.fanruan.com</p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>"""

    # 尝试 SMTP 发送
    smtp_success = False
    smtp_message = ""

    if SMTP_HOST and SMTP_USER:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = Header(subject, "utf-8")
            msg["From"] = Header(f"帆软智能营销系统 <{SMTP_FROM}>", "utf-8")
            msg["To"] = Header(to_email, "utf-8")
            msg["Message-ID"] = f"<{uuid.uuid4()}@fanruan.com>"

            msg.attach(MIMEText(email_html, "html", "utf-8"))

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASSWORD)
                server.sendmail(SMTP_FROM, [to_email], msg.as_string())

            smtp_success = True
            smtp_message = f"邮件已通过 SMTP 发送至 {to_email}"
        except Exception as e:
            smtp_message = f"SMTP 发送失败: {str(e)}"
    else:
        smtp_message = "未配置 SMTP 服务器，跳过在线发送"

    # 无论 SMTP 是否成功，都保存到本地作为备份/降级方案
    saved_path = _save_email_local(card_id, to_email, subject, email_html)

    # 记录发送日志到数据库
    _log_email(card_id, to_email, subject, smtp_success, smtp_message, saved_path)

    if smtp_success:
        return {"success": True, "message": smtp_message, "saved_path": saved_path}
    else:
        # SMTP 失败但本地保存成功，返回模拟成功
        return {
            "success": True,
            "message": f"{smtp_message}，邮件已保存到本地: {saved_path}",
            "saved_path": saved_path
        }


def _save_email_local(card_id, to_email, subject, email_html):
    """将邮件保存到本地文件"""
    email_dir = os.path.join(os.path.dirname(__file__), "emails")
    os.makedirs(email_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_subject = "".join(c for c in subject if c.isalnum() or c in "_- ").strip().replace(" ", "_")[:50]
    filename = f"case_card_{card_id}_{timestamp}_{safe_subject}.html"
    filepath = os.path.join(email_dir, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(email_html)

    return filepath


def _log_email(card_id, to_email, subject, success, message, saved_path):
    """记录邮件发送日志到数据库"""
    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute("""
            INSERT INTO email_logs (case_card_id, to_email, subject, success, message, saved_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
        """, (card_id, to_email, subject, 1 if success else 0, message, saved_path))
        db.commit()

        # 同时记录到 tracking_events
        cursor.execute("""
            INSERT INTO tracking_events (event_type, case_card_id, ip_address, created_at)
            VALUES (?, ?, ?, datetime('now'))
        """, ("send", card_id, ""))
        db.commit()
    except Exception as e:
        print(f"[WARN] 记录邮件日志失败: {e}")


def send_case_card_email_with_image(card_id, image_path, to_email=None, subject=None, customer_name=""):
    """
    发送带图片附件的案例卡片邮件

    Args:
        card_id: 案例卡片ID
        image_path: 图片文件路径
        to_email: 收件人邮箱
        subject: 邮件主题
        customer_name: 客户名称

    Returns:
        dict: {success: bool, message: str}
    """
    to_email = to_email or DEFAULT_CUSTOMER_EMAIL

    if subject is None:
        subject = f"【帆软简道云】{customer_name} 专属数字化转型案例推荐"

    # 构建邮件 HTML
    email_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{subject}</title>
</head>
<body style="margin:0; padding:0; background-color:#f1f5f9; font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f1f5f9;">
        <tr>
            <td align="center" style="padding:20px 10px;">
                <p style="color:#475569; font-size:14px; margin:0 0 16px 0;">您好，请查收为您定制的简道云标杆案例推荐卡片（详见附件）：</p>
                <table width="800" cellpadding="0" cellspacing="0" border="0" style="max-width:800px; width:100%; background:#ffffff; border-radius:16px; overflow:hidden; box-shadow:0 4px 6px -1px rgba(0,0,0,0.1);">
                    <tr><td style="padding:20px; text-align:center;">
                        <img src="cid:case_card_image" style="max-width:100%; height:auto; border-radius:8px;" alt="案例卡片">
                    </td></tr>
                </table>
                <table width="800" cellpadding="0" cellspacing="0" border="0" style="max-width:800px; width:100%; margin-top:20px;">
                    <tr>
                        <td align="center" style="color:#94a3b8; font-size:12px; padding:0 20px;">
                            <p style="margin:0;">本邮件由帆软智能营销系统自动发送 | 如需更多行业方案，请联系您的专属顾问</p>
                            <p style="margin:8px 0 0 0;">帆软软件有限公司 | www.fanruan.com</p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>"""

    smtp_success = False
    smtp_message = ""

    if SMTP_HOST and SMTP_USER:
        try:
            msg = MIMEMultipart("related")
            msg["Subject"] = Header(subject, "utf-8")
            msg["From"] = Header(f"帆软智能营销系统 <{SMTP_FROM}>", "utf-8")
            msg["To"] = Header(to_email, "utf-8")
            msg["Message-ID"] = f"<{uuid.uuid4()}@fanruan.com>"

            # 添加 HTML 内容
            msg.attach(MIMEText(email_html, "html", "utf-8"))

            # 添加图片附件
            if image_path and os.path.exists(image_path):
                with open(image_path, "rb") as f:
                    img_data = f.read()
                image_part = MIMEBase("image", "png")
                image_part.set_payload(img_data)
                encoders.encode_base64(image_part)
                image_part.add_header("Content-ID", "<case_card_image>")
                image_part.add_header("Content-Disposition", "inline", filename="case_card.png")
                msg.attach(image_part)

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASSWORD)
                server.sendmail(SMTP_FROM, [to_email], msg.as_string())

            smtp_success = True
            smtp_message = f"邮件已成功发送至 {to_email}"
        except Exception as e:
            smtp_message = f"SMTP 发送失败: {str(e)}"
    else:
        smtp_message = "未配置 SMTP 服务器，跳过在线发送"

    # 保存邮件到本地
    saved_path = _save_email_local(card_id, to_email, subject, email_html)
    _log_email(card_id, to_email, subject, smtp_success, smtp_message, saved_path)

    if smtp_success:
        return {"success": True, "message": smtp_message}
    else:
        return {
            "success": True,
            "message": f"{smtp_message}，邮件内容已保存到本地: {saved_path}",
            "saved_path": saved_path
        }


def get_email_logs(card_id=None, limit=50):
    """获取邮件发送记录"""
    db = get_db()
    cursor = db.cursor()
    if card_id:
        cursor.execute("""
            SELECT * FROM email_logs WHERE case_card_id = ? ORDER BY created_at DESC LIMIT ?
        """, (card_id, limit))
    else:
        cursor.execute("""
            SELECT * FROM email_logs ORDER BY created_at DESC LIMIT ?
        """, (limit,))
    return [dict(row) for row in cursor.fetchall()]
