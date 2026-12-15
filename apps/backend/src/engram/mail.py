"""Explicit SMTP delivery. No paid fallback, automatic retry, or credentials in responses."""

import re
import smtplib
import ssl
from email.message import EmailMessage
from typing import Literal

from engram.core.config import Settings

Delivery = Literal["accepted", "unconfigured", "failed"]


def send_invitation(config: Settings, email: str, token: str) -> Delivery:
    """Called only after PostgreSQL has authorized and persisted the invitation.

    SMTP acceptance is not proof of delivery. A failed/ambiguous send keeps the
    invitation valid for manual sharing; never retry automatically or mint a second token.
    """
    if not config.smtp_host:
        return "unconfigured"
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
        return "failed"
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,128}", token):
        return "failed"
    message = EmailMessage()
    message["From"] = config.smtp_from
    message["To"] = email
    message["Subject"] = "You're invited to an Engram workspace"
    message.set_content(
        "You've been invited to join a workspace on Engram.\n\n"
        "Sign in with this email address, then open this invitation:\n"
        f"{config.web_origin}/onboarding#invite={token}\n\n"
        "This invitation expires in 48 hours and can be used once.\n"
        "If you weren't expecting this invitation, you can ignore this email.\n"
    )
    context = ssl.create_default_context()
    try:
        connection: smtplib.SMTP
        if config.smtp_port == 465:
            connection = smtplib.SMTP_SSL(
                config.smtp_host, config.smtp_port, timeout=10, context=context
            )
        else:
            connection = smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=10)
        with connection as smtp:
            if config.smtp_port == 587:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
            smtp.login(config.smtp_username, config.smtp_password.get_secret_value())
            refused = smtp.send_message(message)
            return "failed" if refused else "accepted"
    except (smtplib.SMTPException, OSError, ValueError):
        return "failed"
