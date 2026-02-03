"""
次日 9 点通知：桌面通知、邮件、Webhook（钉钉/飞书等）。
"""
import os
from pathlib import Path

try:
    from plyer import notification as plyer_notification
except Exception:
    plyer_notification = None


def notify_desktop(title: str, message: str) -> None:
    """发送桌面通知。"""
    if plyer_notification is None:
        return
    try:
        plyer_notification.notify(title=title, message=message[:500], timeout=10)
    except Exception:
        pass


def notify_email(
    smtp_host: str,
    smtp_port: int,
    from_addr: str,
    to_addrs: list[str],
    password: str,
    subject: str,
    body: str,
) -> None:
    """发送邮件。"""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_addrs)
    msg.attach(MIMEText(body, "plain", "utf-8"))
    with smtplib.SMTP(smtp_host, smtp_port) as s:
        s.starttls()
        s.login(from_addr, password)
        s.sendmail(from_addr, to_addrs, msg.as_string())


def notify_webhook(url: str, payload: dict, webhook_type: str = "generic") -> None:
    """发送 Webhook（钉钉/飞书/企业微信等）。"""
    import json
    import requests
    if webhook_type == "dingtalk":
        body = {"msgtype": "text", "text": {"content": payload.get("text", "")}}
    elif webhook_type == "feishu":
        body = {"msg_type": "text", "content": {"text": payload.get("text", "")}}
    elif webhook_type == "wecom":
        body = {"msgtype": "text", "text": {"content": payload.get("text", "")}}
    else:
        body = payload
    requests.post(url, json=body, timeout=10)


def send_daily_notification(
    date_str: str,
    papers_count: int,
    daily_summary_path: str | Path,
    config: dict,
) -> None:
    """
    根据 config 中的 notification 配置，发送当日总结通知。
    """
    with open(daily_summary_path, "r", encoding="utf-8") as f:
        summary_text = f.read()
    title = f"论文追踪 · {date_str} · 共 {papers_count} 篇"
    message = f"今日论文 {papers_count} 篇\n\n{summary_text[:800]}..."

    notif = config.get("notification", {})
    if notif.get("desktop", True):
        notify_desktop(title, message)

    email_cfg = notif.get("email", {})
    if email_cfg.get("enabled") and email_cfg.get("to_addrs"):
        password = os.environ.get(email_cfg.get("password_env", "EMAIL_PASSWORD"), "")
        if password:
            notify_email(
                smtp_host=email_cfg["smtp_host"],
                smtp_port=int(email_cfg.get("smtp_port", 587)),
                from_addr=email_cfg["from_addr"],
                to_addrs=email_cfg["to_addrs"],
                password=password,
                subject=title,
                body=summary_text,
            )

    webhook_cfg = notif.get("webhook", {})
    if webhook_cfg.get("enabled") and webhook_cfg.get("url"):
        notify_webhook(
            webhook_cfg["url"],
            {"text": f"{title}\n\n{summary_text[:2000]}"},
            webhook_cfg.get("type", "generic"),
        )
