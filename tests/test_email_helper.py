import os
import glob
import pytest
from unittest.mock import MagicMock, patch
from email_helper import send_summary_email, get_smtp_config


def test_send_summary_email_unconfigured(monkeypatch, tmp_path):
    monkeypatch.setenv("SMTP_USER", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    monkeypatch.setenv("RECIPIENT_EMAIL", "")

    summary = "Nom : Jean\nNuméro : 514-000-0000\nRaison : Consultation"
    result = send_summary_email(summary, caller_number="+15140000000")

    # Si non configuré, doit renvoyer False sans lever d'exception
    assert result is False

    # Doit avoir archivé localement
    local_files = glob.glob(os.path.join(os.path.dirname(__file__), "..", "local_emails", "*.txt"))
    assert len(local_files) > 0


@patch("smtplib.SMTP")
def test_send_summary_email_success(mock_smtp_class, monkeypatch):
    monkeypatch.setenv("SMTP_SERVER", "smtp.test.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "real.assistant@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "vrai_mot_de_passe_secret_app")
    monkeypatch.setenv("RECIPIENT_EMAIL", "boss@gmail.com")

    mock_server = MagicMock()
    mock_smtp_class.return_value.__enter__.return_value = mock_server

    summary = "Nom : Céline\nRaison : Devis"
    result = send_summary_email(summary, caller_number="+15145551122")

    assert result is True
    assert mock_server.starttls.called
    assert mock_server.login.called
    assert mock_server.send_message.called


@patch("smtplib.SMTP_SSL")
def test_send_summary_email_ssl_resend(mock_smtp_ssl_class, monkeypatch):
    monkeypatch.delenv("SMTP_SERVER", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)

    monkeypatch.setenv("EMAIL_HOST", "smtp.resend.com")
    monkeypatch.setenv("EMAIL_PORT", "465")
    monkeypatch.setenv("EMAIL_USER", "resend")
    monkeypatch.setenv("EMAIL_PASSWORD", "re_dummy_test_key_123")
    monkeypatch.setenv("EMAIL_FROM", "MonEUF <bon jour@moneuf.ca>")
    monkeypatch.setenv("RECIPIENT_EMAIL", "alielamri23@gmail.com")

    mock_server = MagicMock()
    mock_smtp_ssl_class.return_value.__enter__.return_value = mock_server

    summary = "Nom : Jean\nRaison : Soumission"
    result = send_summary_email(summary, caller_number="+15141234567")

    assert result is True
    assert mock_smtp_ssl_class.called
    assert mock_server.login.called
    assert mock_server.login.call_args[0] == ("resend", "re_dummy_test_key_123")
    assert mock_server.send_message.called

    sent_msg = mock_server.send_message.call_args[0][0]
    assert sent_msg["From"] == "MonEUF <bonjour@moneuf.ca>"
    assert sent_msg["To"] == "alielamri23@gmail.com"

