"""API tests for the public profile chatbot, with the model call mocked."""
import pytest

from api import profile_chat
from api.ai_gateway import AICallResult


def _result(text=None, outcome="success", error=None):
    return AICallResult(text=text, provider="groq", model="m", tokens_in=1, tokens_out=1,
                        latency_ms=1.0, outcome=outcome, error=error)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("PROFILE_CHAT_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.delenv("PROFILE_CHAT_ENABLED", raising=False)
    monkeypatch.setattr(profile_chat, "log_ai_call", lambda *a, **k: None)


@pytest.fixture
def model(monkeypatch, enabled):
    calls = []

    def fake_complete(system, user, **kw):
        calls.append({"system": system, "user": user, **kw})
        return fake_complete.reply
    fake_complete.reply = _result("Rabin works with Java, TypeScript and Python.")
    monkeypatch.setattr(profile_chat, "complete", fake_complete)
    fake_complete.calls = calls
    return fake_complete


def test_status_reports_disabled_without_a_key(client, monkeypatch):
    monkeypatch.setenv("PROFILE_CHAT_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert client.get("/api/profile-chat/status").json() == {"enabled": False}


def test_status_reports_enabled_with_a_key(client, enabled):
    assert client.get("/api/profile-chat/status").json() == {"enabled": True}


def test_answer_is_grounded_and_cites_sources(client, model):
    r = client.post("/api/profile-chat", json={"question": "Does Rabin know Java?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Rabin works with Java, TypeScript and Python."
    assert "Programming languages" in body["sources"]
    assert body["prompt_version"] == profile_chat.PROFILE_CHAT_PROMPT_VERSION
    call = model.calls[0]
    assert "[Programming languages]" in call["user"]
    assert call["provider"] == "groq"
    assert call["model"] == profile_chat.DEFAULT_MODEL
    assert call["temperature"] == profile_chat.TEMPERATURE
    assert "<style>" in call["user"]


def test_no_auth_needed(client, model):
    client.headers.pop("Authorization", None)
    assert client.post("/api/profile-chat", json={"question": "What is Rabin's current role?"}).status_code == 200


def test_off_topic_question_is_refused_without_calling_the_model(client, model):
    r = client.post("/api/profile-chat", json={"question": "zzqx blorf"})
    assert r.status_code == 200
    assert r.json()["answer"] == profile_chat.NO_ANSWER
    assert r.json()["sources"] == []
    assert model.calls == []


def test_model_refusal_cites_nothing(client, model):
    model.reply = _result(profile_chat.NO_ANSWER)
    r = client.post("/api/profile-chat", json={"question": "What is Rabin's favourite Java book?"})
    assert r.json() == {"answer": profile_chat.NO_ANSWER, "sources": [],
                        "prompt_version": profile_chat.PROFILE_CHAT_PROMPT_VERSION}


def test_model_failure_is_a_502_without_internal_detail(client, model):
    model.reply = _result(outcome="error", error="401 invalid key sk-secret")
    r = client.post("/api/profile-chat", json={"question": "Does Rabin know Java?"})
    assert r.status_code == 502
    assert "sk-secret" not in r.text


def test_disabled_endpoint_is_a_404(client, monkeypatch):
    monkeypatch.setenv("PROFILE_CHAT_ENABLED", "0")
    assert client.post("/api/profile-chat", json={"question": "Java?"}).status_code == 404


@pytest.mark.parametrize("question", ["", "   ", "x" * (profile_chat.MAX_QUESTION_CHARS + 1)])
def test_invalid_questions_are_rejected(client, model, question):
    assert client.post("/api/profile-chat", json={"question": question}).status_code == 422
    assert model.calls == []


def test_endpoint_is_rate_limited():
    from api.routers.profile_chat import ask_profile
    from api.rate_limit import limiter
    limits = limiter._route_limits.get(f"{ask_profile.__module__}.{ask_profile.__name__}", [])
    assert [str(lim.limit) for lim in limits] == ["10 per 1 minute"]


def test_blank_question_422_has_the_standard_validation_shape(client, model):
    r = client.post("/api/profile-chat", json={"question": "   "})
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)
