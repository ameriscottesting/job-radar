"""Sending the digest by email over SMTP (e.g. Gmail with an app password)."""

from __future__ import annotations

import os
import smtplib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.message import EmailMessage


class EmailConfigError(ValueError):
    pass


@dataclass(frozen=True)
class EmailSettings:
    host: str
    port: int
    user: str
    password: str
    to: str
    sender: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> EmailSettings:
        required = ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "DIGEST_TO"]
        missing = [name for name in required if not env.get(name)]
        if missing:
            raise EmailConfigError("missing email settings: " + ", ".join(missing))
        port_text = env.get("SMTP_PORT") or "465"  # unset secrets arrive as ""
        if not port_text.isdigit():
            raise EmailConfigError(f"SMTP_PORT must be a number, got '{port_text}'")
        return cls(
            host=env["SMTP_HOST"],
            port=int(port_text),
            user=env["SMTP_USER"],
            password=env["SMTP_PASSWORD"],
            to=env["DIGEST_TO"],
            sender=env.get("DIGEST_FROM") or env["SMTP_USER"],
        )


def build_message(settings: EmailSettings, subject: str, text: str, html_body: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.sender
    message["To"] = settings.to
    message.set_content(text)
    message.add_alternative(html_body, subtype="html")
    return message


def send(
    settings: EmailSettings,
    subject: str,
    text: str,
    html_body: str,
    smtp_factory: Callable[..., smtplib.SMTP] = smtplib.SMTP_SSL,
) -> None:
    message = build_message(settings, subject, text, html_body)
    with smtp_factory(settings.host, settings.port, timeout=30) as smtp:
        smtp.login(settings.user, settings.password)
        smtp.send_message(message)
