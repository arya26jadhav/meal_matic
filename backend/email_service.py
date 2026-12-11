import logging
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("uvicorn.error")

GMAIL_USER = os.getenv("GMAIL_USER")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587

# .strip() guards against stray spaces or newlines pasted into Render's Environment tab
SENDGRID_API_KEY = (os.getenv("SENDGRID_API_KEY") or "").strip()
SENDGRID_FROM_EMAIL = (os.getenv("SENDGRID_FROM_EMAIL") or "").strip()


def _build_html(otp: str) -> str:
    return f"""
    <h2>EDI Login Verification</h2>
    <p>Your One-Time Password (OTP) is:</p>
    <h1>{otp}</h1>
    <p>This OTP is valid for 5 minutes.</p>
    <p>If you did not request this login, please ignore this email.</p>
    <br>
    <p>EDI School Meal Management System</p>
    """


def _send_via_sendgrid(to_email: str, subject: str, html_body: str) -> None:
    payload = {
        "personalizations": [{"to": [{"email": to_email}]}],
        "from": {"email": SENDGRID_FROM_EMAIL, "name": "MealMatic"},
        "subject": subject,
        "content": [{"type": "text/html", "value": html_body}],
    }
    response = httpx.post(
        "https://api.sendgrid.com/v3/mail/send",
        headers={
            "Authorization": f"Bearer {SENDGRID_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=10,
    )
    if response.status_code >= 300:
        raise RuntimeError(
            f"SendGrid error {response.status_code}: {response.text[:300]}"
        )


def _send_via_gmail(to_email: str, subject: str, html_body: str) -> None:
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        raise RuntimeError("Gmail fallback is not configured (GMAIL_USER / GMAIL_APP_PASSWORD missing)")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = GMAIL_USER
    msg["To"] = to_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
        server.starttls()
        server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        server.sendmail(GMAIL_USER, [to_email], msg.as_string())


def send_otp_email(to_email: str, otp: str):
    subject = "EDI Login OTP"
    html_body = _build_html(otp)

    try:
        if SENDGRID_API_KEY and SENDGRID_FROM_EMAIL:
            logger.info("Sending OTP via SendGrid")
            _send_via_sendgrid(to_email, subject, html_body)
        else:
            logger.warning(
                "SendGrid not configured (key set: %s, from set: %s), "
                "falling back to Gmail SMTP",
                bool(SENDGRID_API_KEY),
                bool(SENDGRID_FROM_EMAIL),
            )
            _send_via_gmail(to_email, subject, html_body)
    except Exception:
        logger.exception("OTP email failed")
        raise
