import pytest
from conversation import (
    get_or_create_conversation,
    add_message,
    get_messages,
    mark_complete,
    is_conversation_complete,
    increment_silence,
    reset_silence,
    get_silence_count,
    set_caller_number,
    get_caller_number,
    end_conversation,
    clear_all,
    get_all_active_calls,
)


@pytest.fixture(autouse=True)
def setup_teardown():
    clear_all()
    yield
    clear_all()


def test_create_and_retrieve_conversation():
    conv = get_or_create_conversation("call-123", "+15145550100")
    assert conv is not None
    assert conv["complete"] is False
    assert conv["caller_number"] == "+15145550100"
    assert conv["silence_count"] == 0
    assert len(conv["messages"]) == 0

    # Vérification que le rappel avec le même SID renvoie la même instance
    conv2 = get_or_create_conversation("call-123")
    assert conv2 is conv


def test_add_message():
    add_message("call-123", role="assistant", text="Bonjour !")
    add_message("call-123", role="caller", text="Allô, je m'appelle Luc.")

    # Tentative d'ajout d'un message vide (doit être ignoré)
    add_message("call-123", role="caller", text="   ")

    messages = get_messages("call-123")
    assert len(messages) == 2
    assert messages[0]["role"] == "assistant"
    assert messages[0]["text"] == "Bonjour !"
    assert messages[1]["role"] == "caller"
    assert messages[1]["text"] == "Allô, je m'appelle Luc."


def test_mark_complete():
    assert is_conversation_complete("call-123") is False
    mark_complete("call-123")
    assert is_conversation_complete("call-123") is True


def test_silence_counter():
    assert get_silence_count("call-123") == 0
    assert increment_silence("call-123") == 1
    assert increment_silence("call-123") == 2
    assert get_silence_count("call-123") == 2

    reset_silence("call-123")
    assert get_silence_count("call-123") == 0


def test_caller_number_helpers():
    assert get_caller_number("call-123") == "Inconnu"
    set_caller_number("call-123", "+14185551234")
    assert get_caller_number("call-123") == "+14185551234"


def test_end_conversation():
    get_or_create_conversation("call-123")
    assert "call-123" in get_all_active_calls()
    deleted = end_conversation("call-123")
    assert deleted is not None
    assert "call-123" not in get_all_active_calls()
    # Un nouvel appel avec le même SID doit créer une structure vierge
    new_conv = get_or_create_conversation("call-123")
    assert len(new_conv["messages"]) == 0
