import io
import urllib.error
import urllib.parse

import pytest

import whatsapp_service as w


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def callmebot(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_PROVIDER", "callmebot")
    monkeypatch.setattr(w, "CALLMEBOT_PHONE", "+5511999999999")
    monkeypatch.setattr(w, "CALLMEBOT_APIKEY", "123456")


def patch_urlopen(monkeypatch, result):
    calls = []

    def fake(url, timeout=None):
        calls.append(url)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(w.urllib.request, "urlopen", fake)
    return calls


def test_callmebot_sends_encoded_message(monkeypatch, callmebot):
    calls = patch_urlopen(monkeypatch, FakeResponse(b"Message queued."))
    w.send_whatsapp_message("📩 *Email*\nLinha 2 & mais")
    params = urllib.parse.parse_qs(urllib.parse.urlparse(calls[0]).query)
    assert params["phone"] == ["+5511999999999"]
    assert params["apikey"] == ["123456"]
    assert params["text"] == ["📩 *Email*\nLinha 2 & mais"]


def test_callmebot_missing_config(monkeypatch, callmebot):
    monkeypatch.setattr(w, "CALLMEBOT_APIKEY", "")
    with pytest.raises(RuntimeError, match="não configurados"):
        w.send_whatsapp_message("oi")


def test_callmebot_error_in_body(monkeypatch, callmebot):
    patch_urlopen(monkeypatch, FakeResponse(b"APIKey is invalid"))
    with pytest.raises(RuntimeError, match="recusou"):
        w.send_whatsapp_message("oi")


def test_callmebot_http_error_hides_apikey(monkeypatch, callmebot):
    err = urllib.error.HTTPError("https://x?apikey=123456", 500, "erro", {}, None)
    patch_urlopen(monkeypatch, err)
    with pytest.raises(RuntimeError) as info:
        w.send_whatsapp_message("oi")
    assert "123456" not in str(info.value)


def test_callmebot_unreachable(monkeypatch, callmebot):
    patch_urlopen(monkeypatch, urllib.error.URLError("sem rede"))
    with pytest.raises(RuntimeError, match="inacessível"):
        w.send_whatsapp_message("oi")


def test_invalid_provider(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_PROVIDER", "zap")
    with pytest.raises(RuntimeError, match="inválido"):
        w.send_whatsapp_message("oi")


def test_twilio_missing_credentials(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_PROVIDER", "twilio")
    monkeypatch.setattr(w, "TWILIO_ACCOUNT_SID", "")
    with pytest.raises(RuntimeError, match="Twilio"):
        w.send_whatsapp_message("oi")


# ---------- Telegram ----------

import json


@pytest.fixture
def telegram(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_PROVIDER", "telegram")
    monkeypatch.setattr(w, "TELEGRAM_BOT_TOKEN", "123:SEGREDO")
    monkeypatch.setattr(w, "TELEGRAM_CHAT_ID", "999")


def tg_ok():
    return FakeResponse(json.dumps({"ok": True, "result": {"message_id": 42}}).encode())


def tg_http_error(code, description):
    body = io.BytesIO(json.dumps({"ok": False, "error_code": code, "description": description}).encode())
    return urllib.error.HTTPError("https://api.telegram.org/bot123:SEGREDO/x", code, "erro", {}, body)


def patch_telegram(monkeypatch, results):
    calls = []

    def fake(request, timeout=None):
        calls.append(json.loads(request.data))
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(w.urllib.request, "urlopen", fake)
    return calls


def test_telegram_sends_markdown(monkeypatch, telegram):
    calls = patch_telegram(monkeypatch, [tg_ok()])
    assert w.send_whatsapp_message("*Assunto:* oi") == "42"
    assert calls[0] == {"chat_id": "999", "text": "*Assunto:* oi", "parse_mode": "Markdown"}


def test_telegram_retries_plain_text_on_markdown_error(monkeypatch, telegram):
    err = tg_http_error(400, "Bad Request: can't parse entities: Can't find end of the entity")
    calls = patch_telegram(monkeypatch, [err, tg_ok()])
    w.send_whatsapp_message("assunto_com_underline")
    assert "parse_mode" not in calls[1]


def test_telegram_error_description_without_token(monkeypatch, telegram):
    patch_telegram(monkeypatch, [tg_http_error(403, "Forbidden: bot was blocked by the user")])
    with pytest.raises(RuntimeError, match="blocked") as info:
        w.send_whatsapp_message("oi")
    assert "SEGREDO" not in str(info.value)


def test_telegram_unreachable_hides_token(monkeypatch, telegram):
    patch_telegram(monkeypatch, [urllib.error.URLError("sem rede")])
    with pytest.raises(RuntimeError, match="inacessível") as info:
        w.send_whatsapp_message("oi")
    assert "SEGREDO" not in str(info.value)


def test_telegram_missing_config(monkeypatch, telegram):
    monkeypatch.setattr(w, "TELEGRAM_CHAT_ID", "")
    with pytest.raises(RuntimeError, match="não configurados"):
        w.send_whatsapp_message("oi")


# ---------- WhatsApp Web ----------


@pytest.fixture
def wweb(monkeypatch):
    monkeypatch.setattr(w, "WHATSAPP_PROVIDER", "whatsappweb")
    monkeypatch.setattr(w, "WHATSAPP_WEB_URL", "http://127.0.0.1:3001")


def test_wweb_sends_text(monkeypatch, wweb):
    calls = []

    def fake(request, timeout=None):
        calls.append(request)
        return FakeResponse(b'{"ok": true, "id": "abc"}')

    monkeypatch.setattr(w.urllib.request, "urlopen", fake)
    assert w.send_whatsapp_message("*oi*") == "abc"
    assert calls[0].full_url == "http://127.0.0.1:3001/send"
    assert json.loads(calls[0].data) == {"text": "*oi*"}


def test_wweb_not_ready(monkeypatch, wweb):
    body = io.BytesIO(b'{"ok": false, "error": "WhatsApp ainda n\\u00e3o conectado"}')
    err = urllib.error.HTTPError("u", 503, "x", {}, body)
    patch_urlopen(monkeypatch, err)
    with pytest.raises(RuntimeError, match="não conectado"):
        w.send_whatsapp_message("oi")


def test_wweb_service_down(monkeypatch, wweb):
    patch_urlopen(monkeypatch, urllib.error.URLError("Connection refused"))
    with pytest.raises(RuntimeError, match="npm start"):
        w.send_whatsapp_message("oi")
