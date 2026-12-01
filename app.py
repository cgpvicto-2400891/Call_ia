"""
CallAI - Serveur principal d'automatisation téléphonique
=========================================================
Ce serveur Flask reçoit les webhooks de Twilio lors d'un appel entrant,
maintient la conversation avec l'appelant grâce à Claude (Anthropic),
et transmet un résumé par courriel dès que la communication prend fin.

Flux Twilio :
1. Appel entrant         -> POST /voice          (Message d'accueil & écoute)
2. Transcription vocale  -> POST /gather         (Boucle conversationnelle LLM)
3. Fin d'appel           -> POST /call-status    (Compte-rendu & notification)
"""

import os
import logging
from flask import Flask, request, Response, jsonify
from twilio.twiml.voice_response import VoiceResponse, Gather
from dotenv import load_dotenv

from conversation import (
    get_or_create_conversation,
    add_message,
    get_messages,
    is_conversation_complete,
    increment_silence,
    reset_silence,
    set_caller_number,
    get_caller_number,
    end_conversation,
    get_all_active_calls,
)
from llm_helper import (
    get_next_question_or_confirmation,
    generate_summary,
    get_owner_name,
)
from email_helper import send_summary_email, get_smtp_config

load_dotenv()

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("callai")

app = Flask(__name__)

# Paramètres de synthèse vocale et d'assistant
VOICE_LANGUAGE = os.getenv("VOICE_LANGUAGE", "fr-CA")
VOICE_NAME = os.getenv("VOICE_NAME", "Polly.Chantal")
MAX_SILENCE_RETRIES = int(os.getenv("MAX_SILENCE_RETRIES", 2))


@app.route("/voice", methods=["GET", "POST"])
def voice():
    """
    Point d'entrée du webhook Twilio lors du décrochage de l'appel.
    Émet le message d'accueil et lance la collecte vocale avec <Gather>.
    """
    call_sid = request.values.get("CallSid", "demo-sid")
    caller_number = request.values.get("From", "Inconnu")
    owner_name = get_owner_name()

    logger.info(f"[/voice] Nouvel appel reçu - SID: {call_sid}, De: {caller_number}")

    # Initialisation de la conversation
    conv = get_or_create_conversation(call_sid, caller_number)

    # Message d'accueil personnalisé
    greeting_text = (
        f"Bonjour, je suis l'assistant de {owner_name}. "
        "Comment puis-je vous aider aujourd'hui ?"
    )

    # Enregistrement du message d'accueil dans l'historique
    if not conv["messages"]:
        add_message(call_sid, role="assistant", text=greeting_text)

    response = VoiceResponse()

    gather = Gather(
        input="speech",
        action="/gather",
        method="POST",
        language=VOICE_LANGUAGE,
        speech_timeout="auto",
    )
    gather.say(greeting_text, language=VOICE_LANGUAGE, voice=VOICE_NAME)
    response.append(gather)

    # Si aucun mot n'est prononcé, redirection vers /gather pour relance
    response.redirect("/gather")

    return Response(str(response), mimetype="application/xml")


@app.route("/gather", methods=["GET", "POST"])
def gather():
    """
    Reçoit la transcription textuelle de la réponse de l'appelant.
    Gère les silences, consulte Claude pour la réplique suivante,
    et raccroche si la conversation est achevée.
    """
    call_sid = request.values.get("CallSid", "demo-sid")
    speech_result = request.values.get("SpeechResult", "").strip()
    caller_number = request.values.get("From")

    if caller_number:
        set_caller_number(call_sid, caller_number)

    response = VoiceResponse()

    # Cas 1 : L'appelant est resté silencieux ou la transcription est vide
    if not speech_result:
        silence_count = increment_silence(call_sid)
        logger.info(f"[/gather] Silence détecté (tentative {silence_count}/{MAX_SILENCE_RETRIES}) pour SID: {call_sid}")

        if silence_count <= MAX_SILENCE_RETRIES:
            repete_text = "Je ne vous ai pas bien entendu. Pourriez-vous répéter s'il vous plaît ?"
            gather = Gather(
                input="speech",
                action="/gather",
                method="POST",
                language=VOICE_LANGUAGE,
                speech_timeout="auto",
            )
            gather.say(repete_text, language=VOICE_LANGUAGE, voice=VOICE_NAME)
            response.append(gather)
            response.redirect("/gather")
        else:
            farewell = "Je ne reçois plus de réponse. N'hésitez pas à nous rappeler ultérieurement. Au revoir !"
            response.say(farewell, language=VOICE_LANGUAGE, voice=VOICE_NAME)
            response.hangup()

        return Response(str(response), mimetype="application/xml")

    # Cas 2 : L'appelant a parlé -> réinitialisation du compteur de silence
    reset_silence(call_sid)
    logger.info(f"[/gather] Appelant ({call_sid}) : {speech_result}")
    add_message(call_sid, role="caller", text=speech_result)

    # Récupération de la décision et de la réponse du LLM
    assistant_reply = get_next_question_or_confirmation(call_sid)
    logger.info(f"[/gather] Assistant ({call_sid}) : {assistant_reply}")
    add_message(call_sid, role="assistant", text=assistant_reply)

    if is_conversation_complete(call_sid):
        # Informations complètes : conclusion et fin d'appel
        response.say(assistant_reply, language=VOICE_LANGUAGE, voice=VOICE_NAME)
        response.hangup()
    else:
        # Poursuite de la collecte d'informations
        gather = Gather(
            input="speech",
            action="/gather",
            method="POST",
            language=VOICE_LANGUAGE,
            speech_timeout="auto",
        )
        gather.say(assistant_reply, language=VOICE_LANGUAGE, voice=VOICE_NAME)
        response.append(gather)
        response.redirect("/gather")

    return Response(str(response), mimetype="application/xml")


@app.route("/call-status", methods=["GET", "POST"])
def call_status():
    """
    Webhook de notification Twilio (statusCallback).
    Appelé lors de la fermeture de la communication (completed, busy, no-answer, failed).
    Génère le compte-rendu final et envoie le courriel.
    """
    call_sid = request.values.get("CallSid", "demo-sid")
    status_val = request.values.get("CallStatus", "completed")
    caller_number = request.values.get("From") or get_caller_number(call_sid)

    logger.info(f"[/call-status] Fin d'appel reçue - SID: {call_sid}, Statut: {status_val}")

    try:
        messages = get_messages(call_sid)
        # On ne génère un résumé que si l'appel a comporté au moins une intervention
        has_caller_messages = any(m.get("role") == "caller" for m in messages)

        if has_caller_messages:
            logger.info(f"[/call-status] Génération du résumé pour {call_sid}...")
            summary = generate_summary(call_sid, caller_number)
            if summary:
                send_summary_email(summary, caller_number=caller_number)
        else:
            logger.info(f"[/call-status] Aucun message de l'appelant pour {call_sid}, pas de résumé.")
    except Exception as e:
        logger.error(f"[/call-status] Erreur lors du traitement final : {e}")
    finally:
        # Libération systématique de la mémoire vive
        end_conversation(call_sid)

    return ("", 204)


@app.route("/", methods=["GET"])
def health_check():
    """Route de vérification de l'état du serveur et de sa configuration."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    has_anthropic = bool(api_key and not api_key.startswith("sk-ant-..."))

    smtp_cfg = get_smtp_config()
    has_smtp = bool(smtp_cfg["user"] and smtp_cfg["password"] and not smtp_cfg["password"].startswith("mot_de_passe"))

    return jsonify({
        "status": "online",
        "service": "CallAI Voice Assistant",
        "owner": get_owner_name(),
        "anthropic_configured": has_anthropic,
        "smtp_configured": has_smtp,
        "active_calls_count": len(get_all_active_calls()),
        "voice": {
            "language": VOICE_LANGUAGE,
            "name": VOICE_NAME,
        }
    })


def setup_ngrok_tunnel(port: int):
    """
    Démarre ou détecte un tunnel ngrok (y compris avec URL réservée fixe).
    Retourne l'URL publique HTTPS ou None si non configuré / désactivé.
    """
    import json
    import atexit
    import subprocess
    import urllib.request

    use_ngrok = os.getenv("USE_NGROK", "true").lower() in ("true", "1", "yes")
    ngrok_url = os.getenv("NGROK_URL", "").strip()

    if not use_ngrok:
        return None

    # 1. Vérifier si un tunnel ngrok tourne déjà sur http://127.0.0.1:4040
    try:
        with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=1) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for t in data.get("tunnels", []):
                if str(port) in t.get("config", {}).get("addr", ""):
                    return t.get("public_url")
    except Exception:
        pass

    # 2. Si non actif, démarrer ngrok avec l'URL réservée si spécifiée
    token = os.getenv("NGROK_AUTHTOKEN", "").strip()
    if token and not token.startswith("colle_"):
        cmd = ["ngrok", "http", str(port)]
        if ngrok_url and "ngrok" in ngrok_url:
            cmd.extend(["--url", ngrok_url])
        cmd.append("--log=stdout")

        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            atexit.register(lambda: proc.terminate() if proc.poll() is None else None)
            import time
            time.sleep(1.5)
            return ngrok_url if ngrok_url else "https://votre-tunnel.ngrok-free.app"
        except Exception as e:
            logger.warning(f"[ngrok] Impossible de démarrer le binaire ngrok : {e}")

    return None


def _print_startup_banner(port: int, debug: bool, public_url: str = None):
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    has_anthropic = bool(
        api_key
        and not api_key.startswith("colle_")
        and not api_key.startswith("sk-ant-...")
        and "..." not in api_key
    )

    smtp_cfg = get_smtp_config()
    has_smtp = bool(
        smtp_cfg["user"]
        and smtp_cfg["password"]
        and not smtp_cfg["user"].startswith("ton.adresse")
        and not smtp_cfg["password"].startswith("colle_")
        and not smtp_cfg["password"].startswith("mot_de_passe")
    )

    print("\n" + "=" * 68)
    print("📞  CALLAI — ASSISTANT TÉLÉPHONIQUE INTELLIGENT (FLASK + TWILIO)")
    print("=" * 68)
    print(f"👤 Propriétaire          : {get_owner_name()}")
    print(f"🎙️  Voix Twilio           : {VOICE_LANGUAGE} ({VOICE_NAME})")
    print(f"🔑 Clé Anthropic         : {'✅ Configurée' if has_anthropic else '⚠️  Non configurée (définir ANTHROPIC_API_KEY dans .env)'}")
    print(f"📧 Notification courriel : {'✅ Configurée (' + smtp_cfg['recipient'] + ')' if has_smtp else '📁 Mode local (archivage dans local_emails/)'}")
    print(f"🌐 Serveur local          : http://localhost:{port}")

    if public_url:
        print("=" * 68)
        print("🎉 TUNNEL NGROK CONNECTÉ AUTOMATIQUEMENT !")
        print(f"   Copiez ces adresses dans votre console Twilio :")
        print(f"   ➡️  A Call Comes In       : {public_url}/voice (HTTP POST)")
        print(f"   ➡️  Call Status Changes   : {public_url}/call-status (HTTP POST)")
    else:
        print(f"📡 Webhook Twilio        : https://<votre-ngrok>.ngrok-free.app/voice")
        print("=" * 68)
        print("💡 ASTUCE NGROK :")
        print("   Pour que ngrok se lance AUTOMATIQUEMENT et vous donne votre URL Twilio,")
        print("   collez votre token gratuit dans .env (NGROK_AUTHTOKEN=...).")
        print("   (Disponible gratuitement sur https://dashboard.ngrok.com/get-started/your-authtoken)")
        print(f"   Ou lancez manuellement dans un autre terminal : ngrok http {port}")

    print("=" * 68 + "\n")


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("DEBUG", "False").lower() in ("true", "1", "yes")
    public_url = setup_ngrok_tunnel(port)
    _print_startup_banner(port, debug, public_url=public_url)
    app.run(host="0.0.0.0", port=port, debug=debug)