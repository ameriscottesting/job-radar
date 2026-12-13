from typing import ClassVar

import pytest

from job_radar.notify import EmailConfigError, EmailSettings, send

ENV = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_USER": "me@example.com",
    "SMTP_PASSWORD": "app-password",
    "DIGEST_TO": "me@example.com",
}


class FakeSMTP:
    instances: ClassVar[list["FakeSMTP"]] = []

    def __init__(self, host, port, timeout):
        self.host, self.port, self.timeout = host, port, timeout
        self.logged_in_as = None
        self.sent = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.logged_in_as = (user, password)

    def send_message(self, message):
        self.sent.append(message)


def test_settings_from_env_with_defaults():
    settings = EmailSettings.from_env(ENV)
    assert settings.port == 465
    assert settings.sender == "me@example.com"


def test_empty_port_from_an_unset_github_secret_uses_the_default():
    assert EmailSettings.from_env({**ENV, "SMTP_PORT": ""}).port == 465


def test_missing_settings_are_all_named():
    with pytest.raises(EmailConfigError, match="SMTP_HOST, SMTP_PASSWORD"):
        EmailSettings.from_env({"SMTP_USER": "x", "DIGEST_TO": "y"})


def test_port_must_be_numeric():
    with pytest.raises(EmailConfigError, match="SMTP_PORT"):
        EmailSettings.from_env({**ENV, "SMTP_PORT": "ssl"})


def test_send_logs_in_and_sends_text_and_html():
    FakeSMTP.instances.clear()
    settings = EmailSettings.from_env({**ENV, "SMTP_PORT": "2465", "DIGEST_FROM": "radar@x.com"})
    send(settings, "Subject line", "plain body", "<p>html body</p>", smtp_factory=FakeSMTP)

    [smtp] = FakeSMTP.instances
    assert (smtp.host, smtp.port) == ("smtp.example.com", 2465)
    assert smtp.logged_in_as == ("me@example.com", "app-password")
    [message] = smtp.sent
    assert message["Subject"] == "Subject line"
    assert message["From"] == "radar@x.com"
    parts = {part.get_content_type(): part.get_content() for part in message.iter_parts()}
    assert "plain body" in parts["text/plain"]
    assert "<p>html body</p>" in parts["text/html"]
