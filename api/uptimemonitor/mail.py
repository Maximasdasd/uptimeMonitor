import smtplib
import ssl
from email.message import EmailMessage
from html import escape

from uptimemonitor.core.config import settings


def account_message(recipient: str, purpose: str, token: str) -> EmailMessage:
    if purpose != "verification":
        raise ValueError("Unknown mail type")
    subject = "Подтвердить почту"
    duration = "24 часа"
    link = f"{settings.PUBLIC_URL}/verify-email#token={token}"
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = recipient
    message["Subject"] = f"UptimeMonitor — {subject}"
    message.set_content(
        f"{subject}\n\nОткройте ссылку в браузере:\n{link}\n\n"
        f"Ссылка действует {duration} с момента запроса и только один раз. "
        "Если вы не отправляли запрос, проигнорируйте письмо."
    )
    message.add_alternative(
        f'<p><a href="{escape(link)}">{subject}</a></p>'
        f"<p>Ссылка действует {duration} с момента запроса и только один раз.</p>"
        "<p>Если вы не отправляли запрос, проигнорируйте письмо.</p>",
        subtype="html",
    )
    return message


def send_smtp(message: EmailMessage) -> None:
    if settings.SMTP_SECURITY == "ssl":
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            settings.SMTP_HOST, settings.SMTP_PORT, timeout=10, context=context
        ) as client:
            client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
            client.send_message(message)

    elif settings.SMTP_SECURITY == "plain":
        if settings.SMTP_HOST not in {"localhost", "127.0.0.1", "mailpit"}:
            raise ValueError("Разрешён только локальный SMTP")
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
            client.send_message(message)
