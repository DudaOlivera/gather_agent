import io
import json
import urllib.error

import pytest

import whatsapp_service as w


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def service_url(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_WEB_URL", "http://127.0.0.1:3001")


def patch_urlopen(monkeypatch, result):
    calls = []

    def fake(request, timeout=None):
        calls.append(request)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(w.urllib.request, "urlopen", fake)
    return calls


def test_sends_text(monkeypatch):
    calls = patch_urlopen(monkeypatch, FakeResponse(b'{"ok": true, "id": "abc"}'))
    assert w.send_whatsapp_message("*oi*") == "abc"
    assert calls[0].full_url == "http://127.0.0.1:3001/send"
    assert json.loads(calls[0].data) == {"text": "*oi*"}


def test_not_ready(monkeypatch):
    body = io.BytesIO(b'{"ok": false, "error": "WhatsApp ainda n\\u00e3o conectado"}')
    patch_urlopen(monkeypatch, urllib.error.HTTPError("u", 503, "x", {}, body))
    with pytest.raises(RuntimeError, match="não conectado"):
        w.send_whatsapp_message("oi")


def test_service_down(monkeypatch):
    patch_urlopen(monkeypatch, urllib.error.URLError("Connection refused"))
    with pytest.raises(RuntimeError, match="npm start"):
        w.send_whatsapp_message("oi")


def test_invalid_response(monkeypatch):
    patch_urlopen(monkeypatch, FakeResponse(b'{"ok": true}'))
    with pytest.raises(RuntimeError, match="resposta inválida"):
        w.send_whatsapp_message("oi")
