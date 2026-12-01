"""
Gestion de l'état des conversations en cours.
===============================================
Chaque appel Twilio possède un identifiant unique : le CallSid.
Comme chaque webhook Twilio est une requête HTTP sans état (stateless),
l'historique de la conversation doit être conservé entre chaque échange.

Ce module maintient l'état en mémoire vive (thread-safe pour les accès de base)
avec suivi des messages, de l'état de complétion, des silences consécutifs
et des informations sur l'appelant.
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

# Structure : { call_sid: { "messages": [...], "complete": False, "caller_number": "...", "silence_count": 0, "created_at": "..." } }
_conversations: Dict[str, Dict[str, Any]] = {}


def get_or_create_conversation(call_sid: Optional[str], caller_number: Optional[str] = None) -> Dict[str, Any]:
    """
    Récupère l'état de la conversation associée au CallSid ou en crée une nouvelle.
    """
    if not call_sid:
        call_sid = "default"

    if call_sid not in _conversations:
        _conversations[call_sid] = {
            "messages": [],
            "complete": False,
            "caller_number": caller_number or "Inconnu",
            "silence_count": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "in_progress",
        }
    elif caller_number and _conversations[call_sid].get("caller_number") in (None, "Inconnu"):
        _conversations[call_sid]["caller_number"] = caller_number

    return _conversations[call_sid]


def add_message(call_sid: Optional[str], role: str, text: str) -> None:
    """
    Ajoute un message à l'historique de la conversation.
    role: "caller" (appelant) ou "assistant"
    """
    if not text or not str(text).strip():
        return
    conv = get_or_create_conversation(call_sid)
    conv["messages"].append({
        "role": role,
        "text": str(text).strip(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


def get_messages(call_sid: Optional[str]) -> List[Dict[str, str]]:
    """Retourne la liste des messages pour un CallSid donné."""
    return get_or_create_conversation(call_sid)["messages"]


def mark_complete(call_sid: Optional[str]) -> None:
    """Marque la conversation comme terminée avec succès (3 infos recueillies)."""
    conv = get_or_create_conversation(call_sid)
    conv["complete"] = True
    conv["status"] = "completed"


def is_conversation_complete(call_sid: Optional[str]) -> bool:
    """Indique si la conversation est considérée comme terminée."""
    return get_or_create_conversation(call_sid)["complete"]


def increment_silence(call_sid: Optional[str]) -> int:
    """Incrémente le compteur de silences consécutifs et renvoie la nouvelle valeur."""
    conv = get_or_create_conversation(call_sid)
    conv["silence_count"] = conv.get("silence_count", 0) + 1
    return conv["silence_count"]


def reset_silence(call_sid: Optional[str]) -> None:
    """Réinitialise le compteur de silences consécutifs après une réponse reçue."""
    conv = get_or_create_conversation(call_sid)
    conv["silence_count"] = 0


def get_silence_count(call_sid: Optional[str]) -> int:
    """Renvoie le nombre actuel de silences consécutifs."""
    return get_or_create_conversation(call_sid).get("silence_count", 0)


def set_caller_number(call_sid: Optional[str], caller_number: str) -> None:
    """Enregistre le numéro de téléphone de l'appelant."""
    conv = get_or_create_conversation(call_sid)
    conv["caller_number"] = caller_number


def get_caller_number(call_sid: Optional[str]) -> str:
    """Retourne le numéro de téléphone enregistré ou 'Inconnu'."""
    return get_or_create_conversation(call_sid).get("caller_number", "Inconnu")


def end_conversation(call_sid: Optional[str]) -> Optional[Dict[str, Any]]:
    """Libère la mémoire une fois l'appel terminé et le résumé envoyé."""
    if not call_sid:
        return None
    return _conversations.pop(call_sid, None)


def clear_all() -> None:
    """Vide toutes les conversations en mémoire (utile pour les tests unitaires)."""
    _conversations.clear()


def get_all_active_calls() -> List[str]:
    """Renvoie la liste des identifiants des appels actuellement en mémoire."""
    return list(_conversations.keys())