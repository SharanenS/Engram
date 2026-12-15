import secrets
import smtplib

import pytest

from engram import mail
from engram.core.config import Settings


def configured(**changes):
    return Settings(
        smtp_host="smtp.example.com",
        smtp_username="synthetic@example.com",
        smtp_password=secrets.token_urlsafe(16),
        smtp_from="synthetic@example.com",
        **changes,
    )


def test_unconfigured_mail_never_connects(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("SMTP must not be contacted")

    monkeypatch.setattr(smtplib, "SMTP", forbidden)
    assert mail.send_invitation(Settings(), "recipient@example.com", "x" * 43) == "unconfigured"


@pytest.mark.parametrize("port", [465, 587])
def test_mail_authenticates_only_after_verified_tls(monkeypatch, port):
    events = []

    class SMTP:
        def __init__(self, host, port, **kwargs):
            events.append(("connect", port, kwargs))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def ehlo(self):
            pass

        def starttls(self, *, context):
            events.append(("tls", context))

        def login(self, *args):
            events.append(("login",))

        def send_message(self, message):
            events.append(("send", message))
            return {}

    monkeypatch.setattr(smtplib, "SMTP", SMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", SMTP)
    assert (
        mail.send_invitation(configured(smtp_port=port), "recipient@example.com", "x" * 43)
        == "accepted"
    )
    if port == 587:
        assert events[1][0] == "tls"
        context = events[1][1]
    else:
        context = events[0][2]["context"]
    assert context.check_hostname
    assert context.verify_mode == 2
    assert events[-1][1]["To"] == "recipient@example.com"
    assert "#invite=" + "x" * 43 in events[-1][1].get_content()


def test_mail_failure_is_not_retried_and_invitation_remains_shareable(monkeypatch):
    attempts = []

    def reject(*args, **kwargs):
        attempts.append(1)
        raise smtplib.SMTPException("Private provider detail")

    monkeypatch.setattr(smtplib, "SMTP", reject)
    assert mail.send_invitation(configured(), "recipient@example.com", "x" * 43) == "failed"
    assert len(attempts) == 1


def test_mail_rejects_header_injection_before_connecting(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("SMTP must not be contacted")

    monkeypatch.setattr(smtplib, "SMTP", forbidden)
    assert (
        mail.send_invitation(configured(), "a@example.com\r\nBcc:b@example.com", "x" * 43)
        == "failed"
    )
    with pytest.raises(ValueError):
        Settings(smtp_host="smtp.example.com")
    with pytest.raises(ValueError):
        Settings(smtp_port=25)
    assert Settings.model_validate({"smtp_port": "587"}).smtp_port == 587
