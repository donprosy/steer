"""Accessible, email-client-friendly account email templates."""

from html import escape

BRAND = "STEER"


def _layout(preheader, heading, body):
    return f"""\
<!doctype html>
<html lang="en">
  <head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
  <body style="margin:0;padding:0;background:#f4f7fb;color:#17233a;font-family:Arial,Helvetica,sans-serif;">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;">{escape(preheader)}</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f7fb;padding:32px 12px;">
      <tr><td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border:1px solid #e4eaf2;border-radius:12px;">
          <tr><td style="padding:26px 30px 18px;border-bottom:1px solid #edf1f6;">
            <div style="font-size:13px;font-weight:700;color:#17233a;">{BRAND}</div>
          </td></tr>
          <tr><td style="padding:28px 30px 30px;">
            <h1 style="margin:0 0 16px;font-size:23px;line-height:1.3;color:#142037;">{heading}</h1>
            {body}
          </td></tr>
          <tr><td style="padding:18px 30px;border-top:1px solid #edf1f6;color:#78859a;font-size:12px;line-height:1.6;">
            This is an automated account message from {BRAND}. Please do not reply.
          </td></tr>
        </table>
      </td></tr>
    </table>
  </body>
</html>"""


def render_otp_email(display_name, purpose, code, expires_in_minutes=10):
    name = escape(" ".join(display_name.split()))
    heading = "Your Steer Verification Code"
    if purpose == "email_verification":
        subject = "Verify your email address"
        preheader = (
            f"Your STEER verification code expires in {expires_in_minutes} minutes."
        )
        instruction = "Use this code to verify your email address."
        plain_subject = "Verify your STEER email"
    elif purpose == "password_reset":
        subject = "Your password reset code"
        preheader = (
            f"Your password reset code expires in {expires_in_minutes} minutes."
        )
        instruction = "Use this code to reset your STEER account password."
        plain_subject = "Reset your STEER account password"
    elif purpose == "login_otp":
        subject = "Your sign-in code"
        preheader = f"Your STEER sign-in code expires in {expires_in_minutes} minutes."
        instruction = "Use this code to finish signing in to your STEER account."
        plain_subject = "Your STEER sign-in code"
    else:
        raise ValueError("Unsupported account email purpose.")

    text = (
        f"Hello {display_name},\n\n{instruction}\n\n{code}\n\n"
        f"This one-time code expires in {expires_in_minutes} minutes. "
        "Do not share it with anyone. "
        "If you did not request it, you can ignore this message.\n\n"
        f"{BRAND}"
    )
    body = (
        f'<p style="margin:0 0 18px;color:#4f5f76;font-size:15px;line-height:1.7;">'
        f"Hello {name}, {escape(instruction)}</p>"
        f'<div style="margin:0 0 20px;padding:18px;border-radius:9px;background:#f1f6ff;'
        f'text-align:center;color:#1d4ed8;font-size:32px;font-weight:700;letter-spacing:9px;">'
        f"{escape(code)}</div>"
        '<p style="margin:0 0 12px;color:#4f5f76;font-size:14px;line-height:1.7;">'
        f"This code expires in <strong>{expires_in_minutes} minutes</strong> "
        "and can only be used once.</p>"
        '<p style="margin:0;color:#78859a;font-size:13px;line-height:1.7;">'
        "For your security, never share this code. If you did not request it, you can ignore this email.</p>"
    )
    return plain_subject, text, _layout(preheader, heading, body)


def render_notification_email(display_name, notification):
    name = escape(" ".join(display_name.split()))
    templates = {
        "email_verified": (
            "Email verified successfully",
            "Your email is verified",
            "Your email address has been verified successfully. You can now sign in and securely access your business workspace.",
            "Your STEER email address has been verified. You can now sign in and access your business workspace.",
        ),
        "welcome": (
            "Welcome to STEER",
            "Welcome to STEER",
            "Your account is ready. Sign in to manage your business workspace and continue setting up your account.",
            "Welcome to STEER. Your account is ready. Sign in to access your business workspace.",
        ),
        "password_changed": (
            "Your password was changed",
            "Your password has been changed",
            "The password for your STEER account was changed successfully. If you did not make this change, contact support immediately.",
            "The password for your STEER account was changed successfully. If you did not make this change, contact support immediately.",
        ),
    }
    try:
        subject, heading, html_message, plain_message = templates[notification]
    except KeyError as error:
        raise ValueError("Unsupported account notification.") from error

    text = f"Hello {display_name},\n\n{plain_message}\n\n{BRAND}"
    body = (
        f'<p style="margin:0;color:#4f5f76;font-size:15px;line-height:1.7;">'
        f"Hello {name}, {escape(html_message)}</p>"
    )
    return subject, text, _layout(subject, heading, body)


def render_invitation_email(business_name, role, acceptance_url):
    safe_business = escape(business_name)
    safe_role = escape(role.title())
    safe_url = escape(acceptance_url, quote=True)
    subject = f"Invitation to join {business_name} on STEER"
    text = (
        f"You have been invited to join {business_name} on STEER as a {role}.\n\n"
        f"Accept your invitation: {acceptance_url}\n\n"
        "This invitation expires in 7 days. If you did not expect it, you can ignore this email.\n\n"
        f"{BRAND}"
    )
    body = (
        f'<p style="margin:0 0 18px;color:#4f5f76;font-size:15px;line-height:1.7;">'
        f"You have been invited to join <strong>{safe_business}</strong> as a "
        f"<strong>{safe_role}</strong>.</p>"
        f'<p style="margin:0 0 18px;"><a href="{safe_url}" '
        'style="display:inline-block;padding:12px 20px;border-radius:8px;'
        'background:#1d4ed8;color:#ffffff;text-decoration:none;font-weight:700;">'
        "Accept invitation</a></p>"
        '<p style="margin:0;color:#78859a;font-size:13px;line-height:1.7;">'
        "This invitation expires in 7 days. If you did not expect it, you can ignore this email.</p>"
    )
    return subject, text, _layout(subject, "You are invited to STEER", body)
