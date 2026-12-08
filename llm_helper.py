"""
Intégration avec le LLM (Anthropic Claude).
==============================================
Deux responsabilités :
1. Faire avancer la conversation téléphonique : poser une question ciblée
   ou remercier dès que les informations nécessaires sont recueillies.
2. Générer un résumé clair et exploitable à la fin de l'appel.
"""

import os
import re
import json
import logging
from typing import Optional, Tuple
import anthropic
from dotenv import load_dotenv

from conversation import get_messages, mark_complete, is_conversation_complete

load_dotenv()

logger = logging.getLogger(__name__)

# Modèle par défaut : Claude Haiku 4.5 (rapide et économique, adapté à la voix).
# Peut être remplacé via la variable d'environnement ANTHROPIC_MODEL.
DEFAULT_MODEL = "claude-haiku-4-5"


def get_model() -> str:
    """Retourne le modèle configuré ou la valeur par défaut."""
    return os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)


def get_owner_name() -> str:
    """Retourne le nom du propriétaire de l'assistant."""
    return os.getenv("OWNER_NAME", "M. Ali")


def get_anthropic_client() -> anthropic.Anthropic:
    """
    Initialise le client Anthropic de manière paresseuse (lazy loading).
    Évite les erreurs au démarrage si la clé n'est pas encore configurée.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key or api_key.startswith("sk-ant-...") or "..." in api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY non valide ou manquante. "
            "Renseignez votre clé API dans le fichier .env (console.anthropic.com)."
        )
    return anthropic.Anthropic(api_key=api_key)


def get_system_prompt() -> str:
    owner = get_owner_name()
    return f"""Tu es l'assistant téléphonique vocal de {owner}. Tu réponds aux appels
quand {owner} n'est pas disponible.

Ton objectif est de recueillir avec courtoisie et efficacité 3 informations essentielles :
1. Le nom de l'appelant
2. Son numéro de téléphone de rappel
3. La raison / objet de son appel

Règles strictes :
- Sois concis : 1 à 2 phrases courtes maximum, adaptées à la synthèse vocale.
- Pose UNE SEULE question à la fois.
- Si l'appelant donne déjà plusieurs informations en une phrase, ne lui redemande pas ce qu'il a déjà dit.
- Dès que tu as les 3 informations (nom, numéro, raison), remercie chaleureusement l'appelant,
  assure-lui que {owner} le rappellera rapidement, et formule ta phrase d'adieu.
- Tu dois impérativement répondre UNIQUEMENT en JSON valide (sans aucun bloc markdown, sans texte avant ou après).

Format attendu :
{{"reply": "texte exact à prononcer à haute voix", "complete": false}}

La propriété "complete" doit être true SEULEMENT si tu viens de formuler la phrase d'adieu
après avoir obtenu les 3 informations requises.
"""


def _build_conversation_text(call_sid: Optional[str]) -> str:
    """Formate l'historique de la conversation en texte lisible par le LLM."""
    messages = get_messages(call_sid)
    if not messages:
        return "(Aucun échange pour le moment)"
    lines = []
    for m in messages:
        speaker = "Appelant" if m.get("role") == "caller" else "Assistant"
        lines.append(f"{speaker} : {m.get('text', '')}")
    return "\n".join(lines)


def _extract_json_response(raw_text: str) -> Tuple[str, bool]:
    """
    Extrait la réponse et le flag 'complete' du texte brut renvoyé par le LLM,
    même si celui-ci a entouré sa réponse de balises markdown ```json ... ```.
    """
    cleaned = raw_text.strip()

    # Nettoyage des balises markdown si présentes
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        data = json.loads(cleaned)
        reply = str(data.get("reply", "")).strip()
        complete = bool(data.get("complete", False))
        if reply:
            return reply, complete
    except json.JSONDecodeError:
        # Essai de capture par regex du champ "reply"
        match = re.search(r'"reply"\s*:\s*"([^"]+)"', cleaned)
        if match:
            reply = match.group(1).replace(r"\"", '"')
            complete = '"complete": true' in cleaned.lower() or '"complete":true' in cleaned.lower()
            return reply, complete

    # Filet de sécurité si ce n'est pas du JSON
    # On élimine d'éventuels résidus syntaxiques pour la voix
    sanitized = re.sub(r'[{}\[\]"]', "", cleaned)
    sanitized = re.sub(r'^(reply|complete)\s*:\s*', '', sanitized, flags=re.IGNORECASE)
    return (sanitized or "Merci, pourriez-vous répéter s'il vous plaît ?"), False


def get_next_question_or_confirmation(call_sid: Optional[str]) -> str:
    """
    Transmet l'historique de la conversation au LLM et récupère
    la prochaine phrase à énoncer à l'appelant.
    """
    conversation_text = _build_conversation_text(call_sid)

    user_prompt = f"""Voici la conversation jusqu'à maintenant :

{conversation_text}

Quelle est ta prochaine réponse ?"""

    try:
        client = get_anthropic_client()
        response = client.messages.create(
            model=get_model(),
            max_tokens=300,
            system=get_system_prompt(),
            messages=[{"role": "user", "content": user_prompt}],
        )
        raw_text = response.content[0].text
        reply, complete = _extract_json_response(raw_text)

        if complete:
            mark_complete(call_sid)

        return reply

    except Exception as e:
        logger.error(f"[llm_helper] Erreur lors de l'appel LLM : {e}")
        # Message de secours courtois en cas de panne API ou clé absente
        owner = get_owner_name()
        return (
            f"Bien noté. Pour que {owner} puisse vous recontacter au mieux, "
            "pourriez-vous me préciser votre nom, numéro de téléphone et la raison de votre appel ?"
        )


def _get_summary_system_prompt() -> str:
    owner = get_owner_name()
    return f"""Tu es le secrétaire particulier de {owner}.
Tu rédiges un résumé clair, synthétique et immédiatement exploitable d'un appel téléphonique reçu.
Ce résumé sera envoyé par courriel à {owner}.

Format exact attendu (texte clair, lisible, structuré) :

Nom de l'appelant : [Nom ou 'Non mentionné']
Numéro de téléphone : [Numéro indiqué dans la conversation ou numéro Twilio]
Raison de l'appel : [Objet clair de l'appel]
Degré d'urgence : [Normal / Urgent / Faible]
Résumé détaillé : [2 à 4 phrases résumant la demande de l'appelant et les points importants]
Statut de l'appel : [Complet / Interrompu avant la fin]
"""


def generate_summary(call_sid: Optional[str], caller_number: Optional[str]) -> Optional[str]:
    """
    Génère le résumé de l'appel à partir de la transcription complète.
    Si le LLM est indisponible, produit un compte-rendu textuel de secours.
    """
    messages = get_messages(call_sid)
    if not messages:
        return None

    caller_num = caller_number or "Inconnu"
    is_complete = is_conversation_complete(call_sid)
    conversation_text = _build_conversation_text(call_sid)

    status_note = "L'appel s'est déroulé jusqu'au bout." if is_complete else "L'appelant a raccroché avant la fin de la collecte des informations."

    user_prompt = f"""Numéro Twilio ayant appelé : {caller_num}
Statut : {status_note}

Transcription intégrale de l'appel :
{conversation_text}

Rédige le compte-rendu selon le format demandé."""

    try:
        client = get_anthropic_client()
        response = client.messages.create(
            model=get_model(),
            max_tokens=500,
            system=_get_summary_system_prompt(),
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text.strip()

    except Exception as e:
        logger.error(f"[llm_helper] Erreur lors de la génération du résumé par LLM : {e}")
        # Génération d'un résumé de secours à partir des messages bruts
        return (
            f"Nom de l'appelant : À vérifier dans la transcription\n"
            f"Numéro de téléphone : {caller_num}\n"
            f"Raison de l'appel : Voir transcription ci-dessous\n"
            f"Statut de l'appel : {'Complet' if is_complete else 'Interrompu'}\n\n"
            f"--- Transcription brute ---\n"
            f"{conversation_text}"
        )