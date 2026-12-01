#!/usr/bin/env python3
"""
Simulateur d'appel interactif pour CallAI
=========================================
Permet de tester l'intégralité du flux d'appel vocal directement
dans le terminal, sans nécessiter de compte Twilio ou de tunnel ngrok.

Usage :
  python simulate_call.py                 # Mode interactif avec votre clé API Anthropic
  python simulate_call.py --mock-llm      # Mode interactif hors-ligne (sans clé API)
  python simulate_call.py --auto          # Mode automatique
  python simulate_call.py --auto --mock-llm # Mode automatique hors-ligne
"""

import sys
import xml.etree.ElementTree as ET
from unittest.mock import patch, MagicMock
from app import app



def parse_twiml_response(xml_text: str):
    """Extrait le texte prononcé par l'assistant et vérifie si l'appel est raccroché."""
    try:
        root = ET.fromstring(xml_text)
        says = [elem.text for elem in root.iter("Say") if elem.text]
        spoken_text = " ".join(says).strip()
        is_hangup = root.find("Hangup") is not None
        return spoken_text, is_hangup
    except Exception as e:
        return f"[Erreur parsing TwiML: {e}]", False


def _mock_llm_flow():
    mock_replies = [
        {"reply": "Enchanté Sophie. Quel est votre numéro de téléphone pour que M. Ali puisse vous rappeler ?", "complete": False},
        {"reply": "Merci. Quel est l'objet de votre appel ?", "complete": False},
        {"reply": "C'est bien noté pour la réunion de demain. M. Ali vous recontactera très vite. Bonne journée !", "complete": True},
    ]
    idx = {"val": 0}

    def mock_create(*args, **kwargs):
        system = kwargs.get("system", "")
        mock_resp = MagicMock()
        mock_content = MagicMock()
        if "résumé" in system.lower() or "compte-rendu" in system.lower():
            mock_content.text = (
                "Nom de l'appelant : Sophie Tremblay\n"
                "Numéro de téléphone : 514 987 6543\n"
                "Raison de l'appel : Confirmation de la réunion de demain à 14h\n"
                "Degré d'urgence : Normal\n"
                "Résumé détaillé : Sophie a appelé pour confirmer sa disponibilité pour le point prévu demain.\n"
                "Statut de l'appel : Complet"
            )
        else:
            current = mock_replies[min(idx["val"], len(mock_replies) - 1)]
            idx["val"] += 1
            import json
            mock_content.text = json.dumps(current)

        mock_resp.content = [mock_content]
        return mock_resp

    return mock_create


def run_call(interactive: bool = True, use_mock: bool = False):
    if use_mock:
        patcher = patch("llm_helper.get_anthropic_client")
        mock_client = patcher.start()
        mock_instance = MagicMock()
        mock_instance.messages.create.side_effect = _mock_llm_flow()
        mock_client.return_value = mock_instance
    else:
        patcher = None

    try:
        _execute_call_session(interactive)
    finally:
        if patcher:
            patcher.stop()


def _execute_call_session(interactive: bool):
    client = app.test_client()
    call_sid = f"SIM-{int(__import__('time').time())}"
    caller_phone = "+1-514-555-0199"

    print("\n" + "=" * 65)
    print("📞  SIMULATEUR D'APPEL TÉLÉPHONIQUE TWILIO - CALLAI")
    print(f"    CallSid : {call_sid}")
    print(f"    Numéro appelant : {caller_phone}")
    print("=" * 65)
    if interactive:
        print("💡 Tapez votre réponse au clavier, ou tapez '/hangup' pour raccrocher.\n")

    # 1. Étape 1 : Appel entrant sur /voice
    print("🔔 [Sonnerie...] Décrochage de l'appel...")
    resp = client.post("/voice", data={"CallSid": call_sid, "From": caller_phone})
    assistant_text, is_hangup = parse_twiml_response(resp.data.decode("utf-8"))

    print(f"\n🤖 Assistant : {assistant_text}\n")

    # Scénario automatisé si non-interactif
    auto_dialogue = [
        "Bonjour, je m'appelle Sophie Tremblay.",
        "Mon numéro est le 514 987 6543.",
        "J'appelle pour confirmer notre réunion de demain à 14 heures.",
    ]
    auto_idx = 0

    # 2. Boucle d'échange sur /gather
    turn = 1
    while not is_hangup:
        if interactive:
            try:
                user_input = input(f"👤 Vous (tour {turn}) : ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nInterruption clavier détectée.")
                break

            if user_input.lower() in ("/hangup", "/quit", "exit"):
                print("\n🔴 Vous avez raccroché le combiné.")
                break
        else:
            if auto_idx < len(auto_dialogue):
                user_input = auto_dialogue[auto_idx]
                auto_idx += 1
                print(f"👤 Appelant (auto {turn}) : {user_input}")
            else:
                user_input = "Merci beaucoup, à demain !"
                print(f"👤 Appelant (auto {turn}) : {user_input}")

        # Envoi de la transcription à /gather
        resp = client.post(
            "/gather",
            data={
                "CallSid": call_sid,
                "From": caller_phone,
                "SpeechResult": user_input,
            },
        )
        assistant_text, is_hangup = parse_twiml_response(resp.data.decode("utf-8"))

        print(f"\n🤖 Assistant : {assistant_text}\n")

        if is_hangup:
            print("📴 [L'assistant a raccroché la ligne - Collecte terminée avec succès]")
            break

        turn += 1
        if turn > 10:
            print("⚠️ Limite de 10 tours atteinte pour la simulation.")
            break

    # 3. Étape 3 : Notification de fin d'appel /call-status
    print("\n" + "-" * 65)
    print("⏳ Envoi du webhook de clôture Twilio (/call-status)...")
    client.post(
        "/call-status",
        data={
            "CallSid": call_sid,
            "CallStatus": "completed",
            "From": caller_phone,
        },
    )
    print("✅ Simulation terminée avec succès.")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    is_auto = "--auto" in sys.argv
    use_mock = "--mock-llm" in sys.argv
    run_call(interactive=not is_auto, use_mock=use_mock)
