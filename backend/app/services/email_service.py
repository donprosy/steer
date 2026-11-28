"""Resend and SMTP delivery for account emails and notifications."""
import json
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app

from app.services.email_templates import (
    render_invitation_email,
    render_notification_email,
    render_otp_email,
)


class EmailDeliveryError(RuntimeError):
    """Raised when an account email cannot be delivered."""


def send_account_token(user, purpose, code, delivery_context=None):
    """Deliver an account OTP through the selected development or email transport."""
    test_sender = current_app.config.get("AUTH_EMAIL_SENDER")
    if test_sender is not None:
        test_sender(user.email, purpose, code)
        return

    if current_app.config.get("AUTH_EMAIL_MODE") == "console":
        if current_app.config.get("APP_ENV") != "development":
            raise EmailDeliveryError(
                "Console authentication email is available only in development."
            )
        purpose_label = delivery_context or {
            "email_verification": "Account email verification",
            "login_otp": "Login OTP verification",
            "password_reset": "Password recovery OTP",
        }.get(purpose, purpose.replace("_", " ").title())
        current_app.logger.warning(
            "STEER DEVELOPMENT OTP | Purpose: %s | Account: %s | Code: %s | "
            "Expires in: %s minutes",
            purpose_label,
            user.email,
            code,
            current_app.config["AUTH_OTP_MINUTES"],
        )
        return

    subject, text, html = render_otp_email(
        user.display_name,
        purpose,
        code,
        current_app.config["AUTH_OTP_MINUTES"],
    )
    if current_app.config.get("AUTH_EMAIL_MODE") == "smtp":
        _send_message(user.email, subject, text, html)
    else:
        _send_resend_message(user.email, subject, text, html)


def send_account_notification(user, notification):
    """Send a non-OTP account notification."""
    subject, text, html = render_notification_email(
        user.display_name, notification
    )
    _send_message(user.email, subject, text, html)


def send_business_invitation_email(recipient, business_name, role, acceptance_url):
    mode = current_app.config.get("AUTH_EMAIL_MODE")
    if mode == "console":
        if current_app.config.get("APP_ENV") != "development":
            raise EmailDeliveryError(
                "Console invitations are available only in development."
            )
        current_app.logger.warning(
            "STEER DEVELOPMENT INVITATION | Recipient: %s | Business: %s | "
            "Role: %s | Link: %s",
            recipient,
            business_name,
            role,
            acceptance_url,
        )
        return

    subject, text, html = render_invitation_email(
        business_name, role, acceptance_url
    )
    if mode == "smtp":
        _send_message(recipient, subject, text, html)
    elif mode == "resend":
        _send_resend_message(recipient, subject, text, html)
    else:
        raise EmailDeliveryError("Authentication email mode is not configured.")


def _send_message(recipient, subject, text, html):
    config = current_app.config
    server = config.get("MAIL_SERVER")
    sender_address = config.get("MAIL_DEFAULT_SENDER") or config.get("MAIL_FROM")
    if not server or not sender_address:
        raise EmailDeliveryError("SMTP server and sender address must be configured.")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((config.get("MAIL_SENDER_NAME", "STEER"), sender_address))
    message["To"] = recipient
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    try:
        if config.get("MAIL_USE_SSL"):
            with smtplib.SMTP_SSL(
                server, config.get("MAIL_PORT", 587), context=context, timeout=15
            ) as connection:
                _authenticate(connection, config)
                connection.send_message(message)
        else:
            with smtplib.SMTP(
                server, config.get("MAIL_PORT", 587), timeout=15
            ) as connection:
                if config.get("MAIL_USE_TLS"):
                    connection.starttls(context=context)
                    connection.ehlo()
                _authenticate(connection, config)
                connection.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise EmailDeliveryError("SMTP could not deliver the account email.") from error


def _send_resend_message(recipient, subject, text, html):
    config = current_app.config
    api_key = config.get("RESEND_API_KEY")
    sender = config.get("AUTH_EMAIL_FROM")
    if not api_key or not sender:
        raise EmailDeliveryError(
            "Resend API key and AUTH_EMAIL_FROM must be configured."
        )

    message = {
        "from": sender,
        "to": [recipient],
        "subject": subject,
        "text": text,
        "html": html,
    }
    request = Request(
        "https://api.resend.com/emails",
        data=json.dumps(message).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            if response.status >= 400:
                current_app.logger.error(
                    "Resend email delivery returned HTTP status %s.",
                    response.status,
                )
                raise EmailDeliveryError("Resend could not deliver the account email.")
    except HTTPError as error:
        current_app.logger.error(
            "Resend rejected an account email with HTTP status %s.",
            error.code,
        )
        raise EmailDeliveryError("Resend could not deliver the account email.") from error
    except (URLError, OSError, TimeoutError) as error:
        current_app.logger.error(
            "Resend account email request failed (%s).",
            type(error).__name__,
        )
        raise EmailDeliveryError("Resend could not deliver the account email.") from error


def _authenticate(connection, config):
    username = config.get("MAIL_USERNAME")
    password = config.get("MAIL_PASSWORD")
    if username and password:
        connection.login(username, password)
