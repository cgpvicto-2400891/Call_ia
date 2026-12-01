import pytest
from unittest.mock import patch, MagicMock
from app import app
from conversation import clear_all, get_messages, mark_complete, add_message


@pytest.fixture
def client():
    app.config["TESTING"] = True
    clear_all()
    with app.test_client() as client:
        yield client
    clear_all()


def test_health_check_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "online"
    assert "owner" in data
    assert "active_calls_count" in data


def test_voice_endpoint(client):
    response = client.post("/voice", data={"CallSid": "call-1", "From": "+15145550001"})
    assert response.status_code == 200
    assert "application/xml" in response.content_type or "text/xml" in response.content_type
    xml = response.data.decode("utf-8")
    assert "<Gather" in xml
    assert "<Say" in xml
    assert "assistant de" in xml

    # Vérification que le message d'accueil a bien été enregistré dans l'historique
    messages = get_messages("call-1")
    assert len(messages) == 1
    assert messages[0]["role"] == "assistant"


@patch("app.get_next_question_or_confirmation")
def test_gather_with_speech(mock_llm, client):
    mock_llm.return_value = "Quel est votre numéro de téléphone ?"

    # Simule l'accueil
    client.post("/voice", data={"CallSid": "call-1", "From": "+15145550001"})

    # L'appelant répond
    response = client.post(
        "/gather",
        data={
            "CallSid": "call-1",
            "From": "+15145550001",
            "SpeechResult": "Je m'appelle Marc Tremblay.",
        },
    )
    assert response.status_code == 200
    xml = response.data.decode("utf-8")
    assert "<Gather" in xml
    assert "Quel est votre numéro de téléphone ?" in xml

    messages = get_messages("call-1")
    assert any(m["role"] == "caller" and "Marc Tremblay" in m["text"] for m in messages)


def test_gather_silence_retry_and_hangup(client):
    client.post("/voice", data={"CallSid": "call-silence", "From": "+15145550001"})

    # 1er silence
    resp1 = client.post("/gather", data={"CallSid": "call-silence", "SpeechResult": ""})
    xml1 = resp1.data.decode("utf-8")
    assert "Je ne vous ai pas bien entendu" in xml1
    assert "<Gather" in xml1

    # 2e silence
    resp2 = client.post("/gather", data={"CallSid": "call-silence", "SpeechResult": ""})
    xml2 = resp2.data.decode("utf-8")
    assert "Je ne vous ai pas bien entendu" in xml2

    # 3e silence -> Dépassement de MAX_SILENCE_RETRIES -> Raccrochage
    resp3 = client.post("/gather", data={"CallSid": "call-silence", "SpeechResult": ""})
    xml3 = resp3.data.decode("utf-8")
    assert "<Hangup" in xml3
    assert "Je ne reçois plus de réponse" in xml3


@patch("app.is_conversation_complete")
@patch("app.get_next_question_or_confirmation")
def test_gather_conversation_complete_hangup(mock_llm, mock_complete, client):
    mock_llm.return_value = "Merci Marc, bonne journée !"
    mock_complete.return_value = True

    client.post("/voice", data={"CallSid": "call-done", "From": "+15145550001"})

    response = client.post(
        "/gather",
        data={"CallSid": "call-done", "SpeechResult": "C'est tout, merci."},
    )
    assert response.status_code == 200
    xml = response.data.decode("utf-8")
    assert "<Hangup" in xml
    assert "Merci Marc, bonne journée !" in xml


@patch("app.generate_summary")
@patch("app.send_summary_email")
def test_call_status_completed(mock_send_email, mock_summary, client):
    mock_summary.return_value = "Résumé complet de l'appel."

    # On ajoute au moins un message de l'appelant
    add_message("call-end", "assistant", "Bonjour")
    add_message("call-end", "caller", "Je veux un devis.")

    response = client.post(
        "/call-status",
        data={"CallSid": "call-end", "CallStatus": "completed", "From": "+15145550001"},
    )
    assert response.status_code == 204
    assert mock_summary.called
    assert mock_send_email.called

    # La mémoire doit être libérée
    assert len(get_messages("call-end")) == 0
