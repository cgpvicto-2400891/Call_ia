import pytest
from unittest.mock import MagicMock, patch
from conversation import add_message, clear_all, is_conversation_complete
from llm_helper import (
    _extract_json_response,
    get_next_question_or_confirmation,
    generate_summary,
)


@pytest.fixture(autouse=True)
def setup_teardown():
    clear_all()
    yield
    clear_all()


def test_extract_json_response_clean_json():
    raw = '{"reply": "Bonjour, quel est votre nom ?", "complete": false}'
    reply, complete = _extract_json_response(raw)
    assert reply == "Bonjour, quel est votre nom ?"
    assert complete is False


def test_extract_json_response_with_markdown_fences():
    raw = '```json\n{"reply": "Merci beaucoup, au revoir !", "complete": true}\n```'
    reply, complete = _extract_json_response(raw)
    assert reply == "Merci beaucoup, au revoir !"
    assert complete is True


def test_extract_json_response_regex_recovery():
    raw = 'Voici ma réponse : {"reply": "Puis-je avoir votre numéro ?", "complete": false}'
    reply, complete = _extract_json_response(raw)
    assert reply == "Puis-je avoir votre numéro ?"
    assert complete is False


def test_extract_json_response_plain_text_fallback():
    raw = "Je ne comprends pas bien, pouvez-vous reformuler ?"
    reply, complete = _extract_json_response(raw)
    assert "Je ne comprends pas bien" in reply
    assert complete is False


@patch("llm_helper.get_anthropic_client")
def test_get_next_question_with_mock(mock_get_client):
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_content = MagicMock()
    mock_content.text = '{"reply": "Quel est votre numéro de téléphone ?", "complete": false}'
    mock_response.content = [mock_content]
    mock_client.messages.create.return_value = mock_response
    mock_get_client.return_value = mock_client

    add_message("test-sid", "caller", "Je m'appelle Alexandre.")

    reply = get_next_question_or_confirmation("test-sid")

    assert reply == "Quel est votre numéro de téléphone ?"
    assert is_conversation_complete("test-sid") is False
    assert mock_client.messages.create.called


@patch("llm_helper.get_anthropic_client")
def test_get_next_question_completion_flag(mock_get_client):
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_content = MagicMock()
    mock_content.text = '{"reply": "C\'est bien noté, M. Ali vous rappellera. Au revoir !", "complete": true}'
    mock_response.content = [mock_content]
    mock_client.messages.create.return_value = mock_response
    mock_get_client.return_value = mock_client

    reply = get_next_question_or_confirmation("test-sid")

    assert "M. Ali vous rappellera" in reply
    assert is_conversation_complete("test-sid") is True


@patch("llm_helper.get_anthropic_client")
def test_generate_summary_with_mock(mock_get_client):
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_content = MagicMock()
    mock_content.text = "Nom : Alexandre\nNuméro : 514-555-1234\nRaison : Prise de rendez-vous"
    mock_response.content = [mock_content]
    mock_client.messages.create.return_value = mock_response
    mock_get_client.return_value = mock_client

    add_message("test-sid", "caller", "Alexandre, 514-555-1234 pour un rendez-vous.")

    summary = generate_summary("test-sid", "+15145551234")
    assert "Alexandre" in summary
    assert "514-555-1234" in summary


def test_generate_summary_empty():
    # Aucun message -> aucun résumé généré
    assert generate_summary("empty-sid", "+15145551234") is None


@patch("llm_helper.get_anthropic_client")
def test_generate_summary_fallback_on_api_error(mock_get_client):
    mock_get_client.side_effect = Exception("API Key Missing or Quota exceeded")

    add_message("err-sid", "caller", "Mon nom est Julie.")
    summary = generate_summary("err-sid", "+15145559999")

    assert summary is not None
    assert "Transcription brute" in summary
    assert "Mon nom est Julie." in summary
