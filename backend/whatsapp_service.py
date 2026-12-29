import json
import urllib.error
import urllib.parse
import urllib.request

from config import (
    WHATSAPP_PROVIDER,
    CALLMEBOT_PHONE,
    CALLMEBOT_APIKEY,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    WHATSAPP_WEB_URL,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_WHATSAPP_FROM,
    TWILIO_WHATSAPP_TO,
)

CALLMEBOT_URL = "https://api.callmebot.com/whatsapp.php"
CALLMEBOT_TIMEOUT_SECONDS = 30
# Trechos que o CallMeBot devolve no corpo da resposta quando algo dá errado.
CALLMEBOT_ERROR_MARKERS = ("error", "invalid", "not activated", "apikey is not")
TELEGRAM_TIMEOUT_SECONDS = 30
WHATSAPP_WEB_TIMEOUT_SECONDS = 60


def _send_twilio(body: str):
    if not all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_TO]):
        raise RuntimeError("Credenciais da Twilio/WhatsApp não configuradas.")

    from twilio.rest import Client

    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    message = client.messages.create(
        body=body,
        from_=TWILIO_WHATSAPP_FROM,
        to=TWILIO_WHATSAPP_TO,
    )
    return message.sid


def _send_callmebot(body: str):
    if not CALLMEBOT_PHONE or not CALLMEBOT_APIKEY:
        raise RuntimeError("CALLMEBOT_PHONE e CALLMEBOT_APIKEY não configurados.")

    query = urllib.parse.urlencode(
        {"phone": CALLMEBOT_PHONE, "text": body, "apikey": CALLMEBOT_APIKEY}
    )
    try:
        with urllib.request.urlopen(
            f"{CALLMEBOT_URL}?{query}", timeout=CALLMEBOT_TIMEOUT_SECONDS
        ) as response:
            text = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        # Não inclui a URL na mensagem: ela contém a API key.
        raise RuntimeError(f"CallMeBot respondeu HTTP {e.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"CallMeBot inacessível: {getattr(e, 'reason', e)}") from None

    lower = text.lower()
    if any(marker in lower for marker in CALLMEBOT_ERROR_MARKERS):
        raise RuntimeError(f"CallMeBot recusou a mensagem: {text.strip()[:200]}")
    return "callmebot"


def _telegram_request(payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TELEGRAM_TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        # A API do Telegram devolve o motivo em JSON mesmo nos erros.
        try:
            return json.load(e)
        except (json.JSONDecodeError, ValueError):
            return {"ok": False, "error_code": e.code, "description": f"HTTP {e.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        # Não inclui a URL na mensagem: ela contém o token do bot.
        raise RuntimeError(f"Telegram inacessível: {getattr(e, 'reason', e)}") from None


def _send_telegram(body: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID não configurados.")

    # O texto usa *negrito* como no WhatsApp, que o Markdown do Telegram entende.
    result = _telegram_request(
        {"chat_id": TELEGRAM_CHAT_ID, "text": body, "parse_mode": "Markdown"}
    )
    # Assuntos com * ou _ soltos quebram o Markdown. Nesse caso, envia como texto puro.
    if not result.get("ok") and "parse entities" in str(result.get("description", "")):
        result = _telegram_request({"chat_id": TELEGRAM_CHAT_ID, "text": body})

    if not result.get("ok"):
        raise RuntimeError(f"Telegram recusou a mensagem: {result.get('description', 'erro desconhecido')}")
    return str(result["result"]["message_id"])


def _send_whatsapp_web(body: str):
    request = urllib.request.Request(
        f"{WHATSAPP_WEB_URL}/send",
        data=json.dumps({"text": body}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=WHATSAPP_WEB_TIMEOUT_SECONDS) as response:
            return json.load(response)["id"]
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e).get("error", f"HTTP {e.code}")
        except (json.JSONDecodeError, ValueError):
            detail = f"HTTP {e.code}"
        raise RuntimeError(f"WhatsApp Web: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(
            f"Serviço whatsapp-web fora do ar em {WHATSAPP_WEB_URL} ({getattr(e, 'reason', e)}). "
            "Rode 'npm start' na pasta whatsapp-web."
        ) from None
    except (json.JSONDecodeError, KeyError, TypeError):
        raise RuntimeError("WhatsApp Web: resposta inválida do serviço.") from None


def send_whatsapp_message(body: str):
    if WHATSAPP_PROVIDER == "whatsappweb":
        return _send_whatsapp_web(body)
    if WHATSAPP_PROVIDER == "callmebot":
        return _send_callmebot(body)
    if WHATSAPP_PROVIDER == "telegram":
        return _send_telegram(body)
    if WHATSAPP_PROVIDER == "twilio":
        return _send_twilio(body)
    raise RuntimeError(
        f"WHATSAPP_PROVIDER inválido: {WHATSAPP_PROVIDER!r} (use whatsappweb, twilio, callmebot ou telegram)."
    )
