import io
import json
import urllib.error

import pytest

import ollama_service as o

VALID = {
    "important": True,
    "priority": "Média",
    "summary": "  Reunião sexta.  ",
    "actions": ["Confirmar", "  "],
    "deadline": None,
}
EMAIL = {"from": "a@b.com", "subject": "Reunião", "snippet": "Sexta 10h", "date": "hoje"}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ollama_reply(content):
    body = json.dumps({"message": {"content": json.dumps(content)}}).encode()
    return FakeResponse(body)


@pytest.fixture(autouse=True)
def reset_cooldown():
    o._unavailable_until = 0.0
    yield
    o._unavailable_until = 0.0


def patch_urlopen(monkeypatch, result):
    calls = []

    def fake(request, timeout=None):
        calls.append((request, timeout))
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(o.urllib.request, "urlopen", fake)
    return calls


def test_validate_normalizes():
    out = o._validate(VALID)
    assert out["priority"] == "média"
    assert out["summary"] == "Reunião sexta."
    assert out["actions"] == ["Confirmar"]
    assert out["deadline"] == ""


def test_validate_accepts_media_without_accent():
    assert o._validate({**VALID, "priority": "media"})["priority"] == "média"


@pytest.mark.parametrize(
    "patch",
    [
        {"priority": "urgentíssima"},
        {"important": "sim"},
        {"summary": "   "},
        {"actions": "ligar"},
    ],
)
def test_validate_rejects_bad_data(patch):
    with pytest.raises(o.OllamaError):
        o._validate({**VALID, **patch})


def test_validate_rejects_non_object():
    with pytest.raises(o.OllamaError):
        o._validate(["x"])


def test_analyze_success_sends_expected_request(monkeypatch):
    calls = patch_urlopen(monkeypatch, ollama_reply(VALID))
    result = o.analyze_email(EMAIL)
    assert result["priority"] == "média"
    request, timeout = calls[0]
    assert request.full_url.endswith("/api/chat")
    sent = json.loads(request.data)
    assert sent["stream"] is False
    assert sent["model"] == o.OLLAMA_MODEL
    assert "Reunião" in sent["messages"][1]["content"]
    assert timeout == o.OLLAMA_TIMEOUT_SECONDS


def test_connection_error_sets_cooldown(monkeypatch):
    calls = patch_urlopen(monkeypatch, urllib.error.URLError("recusado"))
    with pytest.raises(o.OllamaError):
        o.analyze_email(EMAIL)
    with pytest.raises(o.OllamaError, match="aguardando"):
        o.analyze_email(EMAIL)
    assert len(calls) == 1  # segunda chamada nem tentou a rede


def test_timeout_is_ollama_error(monkeypatch):
    patch_urlopen(monkeypatch, TimeoutError())
    with pytest.raises(o.OllamaError):
        o.analyze_email(EMAIL)


def test_model_not_found(monkeypatch):
    err = urllib.error.HTTPError("u", 404, "nf", {}, None)
    patch_urlopen(monkeypatch, err)
    with pytest.raises(o.OllamaError, match="não encontrado"):
        o.analyze_email(EMAIL)


def test_http_500_does_not_set_cooldown(monkeypatch):
    err = urllib.error.HTTPError("u", 500, "erro", {}, None)
    patch_urlopen(monkeypatch, err)
    with pytest.raises(o.OllamaError, match="500"):
        o.analyze_email(EMAIL)
    assert o._unavailable_until == 0.0


def test_invalid_json_content(monkeypatch):
    body = json.dumps({"message": {"content": "isso não é json"}}).encode()
    patch_urlopen(monkeypatch, FakeResponse(body))
    with pytest.raises(o.OllamaError):
        o.analyze_email(EMAIL)


def test_unexpected_body_shape(monkeypatch):
    patch_urlopen(monkeypatch, FakeResponse(b'{"foo": 1}'))
    with pytest.raises(o.OllamaError):
        o.analyze_email(EMAIL)


def test_long_fields_are_clipped(monkeypatch):
    calls = patch_urlopen(monkeypatch, ollama_reply(VALID))
    o.analyze_email({**EMAIL, "snippet": "x" * 5000})
    content = json.loads(calls[0][0].data)["messages"][1]["content"]
    assert len(content) < 2000
