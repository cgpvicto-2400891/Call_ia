"""
Envoi du résumé par courriel.
================================
Prend en charge l'envoi de courriels au format HTML et texte brut (MIMEMultipart)
via SMTP avec authentification (ex: Resend, Gmail via mot de passe d'application, etc.).
Supporte les connexions chiffrées SSL (port 465) et TLS/STARTTLS (port 587).

En l'absence d'identifiants SMTP valides, le courriel est sauvegardé
localement dans le dossier `local_emails/` pour faciliter le test sans configuration.
"""

import os
import re
import ssl
import smtplib
import logging
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15


def _clean_from_email(from_str: str) -> str:
    """Nettoie l'adresse courriel de l'expéditeur, supprimant les espaces accidentels dans l'adresse."""
    if not from_str:
        return ""
    from_str = from_str.strip()
    match = re.match(r'^(.*?)<([^>]+)>(.*)$', from_str)
    if match:
        name_part = match.group(1).strip()
        email_part = match.group(2).replace(" ", "")
        tail = match.group(3).strip()
        if name_part:
            return f"{name_part} <{email_part}>{tail}"
        return f"<{email_part}>{tail}"
    return from_str


def get_smtp_config():
    """Charge la configuration SMTP à partir des variables d'environnement."""
    server = os.getenv("SMTP_SERVER") if "SMTP_SERVER" in os.environ else os.getenv("EMAIL_HOST", "smtp.resend.com")
    if not server:
        server = os.getenv("EMAIL_HOST", "smtp.resend.com")

    port_raw = os.getenv("SMTP_PORT") if "SMTP_PORT" in os.environ else os.getenv("EMAIL_PORT", "465")
    if not port_raw:
        port_raw = os.getenv("EMAIL_PORT", "465")
    try:
        port = int(port_raw)
    except (ValueError, TypeError):
        port = 465

    user = os.getenv("SMTP_USER") if "SMTP_USER" in os.environ else os.getenv("EMAIL_USER", "")
    if user is None:
        user = ""
    user = user.strip()

    password = os.getenv("SMTP_PASSWORD") if "SMTP_PASSWORD" in os.environ else os.getenv("EMAIL_PASSWORD", "")
    if password is None:
        password = ""
    password = password.strip()

    recipient = os.getenv("RECIPIENT_EMAIL") if "RECIPIENT_EMAIL" in os.environ else os.getenv("EMAIL_TO", "")
    if recipient is None:
        recipient = ""
    recipient = recipient.strip()

    from_raw = (
        os.getenv("EMAIL_FROM")
        or os.getenv("SMTP_FROM")
        or (user if "@" in user else "")
    )
    from_email = _clean_from_email(from_raw) or user

    save_local = os.getenv("SAVE_LOCAL_EMAIL", "true").lower() in ("true", "1", "yes")

    return {
        "server": server,
        "port": port,
        "user": user,
        "password": password,
        "from_email": from_email,
        "recipient": recipient,
        "save_local": save_local,
    }


def _save_summary_locally(subject: str, summary: str, caller_number: Optional[str] = None) -> str:
    """Sauvegarde le résumé dans un fichier local pour inspection/débogage."""
    output_dir = os.path.join(os.path.dirname(__file__), "local_emails")
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_caller = (caller_number or "inconnu").replace("+", "").replace(" ", "_")
    filename = f"email_{timestamp}_{safe_caller}.txt"
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"Sujet : {subject}\n")
        f.write(f"Date  : {datetime.now(timezone.utc).isoformat()}\n")
        f.write("=" * 60 + "\n\n")
        f.write(summary)
        f.write("\n")

    logger.info(f"[email_helper] Résumé archivé localement dans : {filepath}")
    return filepath


def send_summary_email(summary: str, caller_number: Optional[str] = None) -> bool:
    """
    Envoie le résumé de l'appel par courriel au propriétaire de l'assistant.
    Retourne True si le courriel a été transmis avec succès, False sinon.
    """
    config = get_smtp_config()
    caller_label = caller_number if caller_number else "Numéro non identifié"
    subject = f"CallAI — Nouveau message d'appel ({caller_label})"

    # Vérification de la configuration SMTP
    is_configured = bool(
        config["user"]
        and config["password"]
        and config["recipient"]
        and not config["password"].startswith("mot_de_passe")
        and not config["password"].startswith("colle_")
        and not config["user"].startswith("ton.adresse")
    )

    if not is_configured:
        logger.warning("[email_helper] Config SMTP incomplète ou valeurs d'exemple détectées.")
        print("\n" + "=" * 50)
        print(f"📧 [NOTIFICATION CALLAI - SIMULATION COURRIEL]")
        print(f"À       : {config['recipient'] or '(Non configuré)'}")
        print(f"Sujet   : {subject}")
        print("-" * 50)
        print(summary)
        print("=" * 50 + "\n")

        if config["save_local"]:
            _save_summary_locally(subject, summary, caller_number)
        return False

    # Construction du message MIME Multipart (texte brut + version HTML)
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config["from_email"]
    msg["To"] = config["recipient"]
    msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")

    # Corps texte brut
    text_part = MIMEText(summary, "plain", "utf-8")
    msg.attach(text_part)

    # Corps HTML soigné
    html_content = f"""
    <!DOCTYPE html>
    <html lang="fr">
    <head>
      <meta charset="utf-8">
      <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f7f9fa; color: #1a1a1a; padding: 20px; }}
        .card {{ background-color: #ffffff; border-radius: 8px; padding: 24px; max-width: 600px; margin: auto; box-shadow: 0 2px 4px rgba(0,0,0,0.08); border-top: 4px solid #0052cc; }}
        h2 {{ color: #0052cc; margin-top: 0; }}
        .meta {{ color: #5e6c84; font-size: 13px; margin-bottom: 20px; }}
        pre {{ background-color: #f4f5f7; padding: 16px; border-radius: 6px; white-space: pre-wrap; font-family: inherit; font-size: 14px; line-height: 1.5; }}
        .footer {{ text-align: center; font-size: 12px; color: #7a869a; margin-top: 24px; }}
      </style>
    </head>
    <body>
      <div class="card">
        <h2>📞 Nouveau message téléphonique CallAI</h2>
        <div class="meta">Reçu le {datetime.now(timezone.utc).strftime("%d/%m/%Y à %H:%M UTC")} | Appelant : {caller_label}</div>
        <pre>{summary}</pre>
        <div class="footer">Généré automatiquement par votre assistant téléphonique CallAI.</div>
      </div>
    </body>
    </html>
    """
    html_part = MIMEText(html_content, "html", "utf-8")
    msg.attach(html_part)

    try:
        if config["port"] == 465:
            ssl_context = ssl.create_default_context()
            with smtplib.SMTP_SSL(config["server"], config["port"], timeout=SMTP_TIMEOUT_SECONDS, context=ssl_context) as server:
                server.login(config["user"], config["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(config["server"], config["port"], timeout=SMTP_TIMEOUT_SECONDS) as server:
                server.starttls()
                server.login(config["user"], config["password"])
                server.send_message(msg)
        logger.info(f"[email_helper] Courriel envoyé avec succès à {config['recipient']}")
        return True
    except Exception as e:
        logger.error(f"[email_helper] Échec de l'envoi SMTP : {e}")
        # En cas d'échec d'envoi réseau, on archive quand même en local
        _save_summary_locally(subject, summary, caller_number)
        return False
