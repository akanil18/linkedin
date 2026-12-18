import logging
from email.message import EmailMessage

import aiosmtplib

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger(__name__)


async def send_email(to: str, subject: str, text: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.from_, to, subject
    msg.set_content(text)
    try:
        await aiosmtplib.send(
            msg,
            hostname=s.smtp_host,
            port=s.smtp_port,
            username=s.smtp_user or None,
            password=s.smtp_password or None,
        )
    except (aiosmtplib.SMTPException, OSError) as e:
        log.error("Sending email failed: %s", type(e).__name__)
        raise AppError(
            "email_failed", "We could not send the email. Try again later.", 503
        ) from None
