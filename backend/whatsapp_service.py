import json
import urllib.error
import urllib.request

from config import WHATSAPP_WEB_URL

WHATSAPP_WEB_TIMEOUT_SECONDS = 60


def send_whatsapp_message(body: str):
    """Envia a mensagem pelo serviço local whatsapp-web e devolve o ID dela."""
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
