import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from dotenv import load_dotenv

load_dotenv()

GMAIL_USER = os.getenv("GMAIL_USER")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def send_otp_email(to_email: str, otp: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "EDI Login OTP"
    msg["From"] = GMAIL_USER
    msg["To"] = to_email

    html_body = f"""
    <h2>EDI Login Verification</h2>
    <p>Your One-Time Password (OTP) is:</p>
    <h1>{otp}</h1>
    <p>This OTP is valid for 5 minutes.</p>
    <p>If you did not request this login, please ignore this email.</p>
    <br>
    <p>EDI School Meal Management System</p>
    """
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        server.sendmail(GMAIL_USER, [to_email], msg.as_string())