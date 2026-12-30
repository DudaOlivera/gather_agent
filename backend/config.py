import os
from dotenv import load_dotenv

load_dotenv()

# Canal de envio das mensagens: "whatsappweb", "twilio", "callmebot" ou "telegram"
WHATSAPP_PROVIDER = os.getenv("WHATSAPP_PROVIDER", "twilio").strip().lower()
WHATSAPP_WEB_URL = os.getenv("WHATSAPP_WEB_URL", "http://127.0.0.1:3001").strip().rstrip("/")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
CALLMEBOT_PHONE = os.getenv("CALLMEBOT_PHONE", "").strip()
CALLMEBOT_APIKEY = os.getenv("CALLMEBOT_APIKEY", "").strip()
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886").strip()
TWILIO_WHATSAPP_TO = os.getenv("TWILIO_WHATSAPP_TO", "").strip()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

GMAIL_CREDENTIALS_FILE = os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json").strip()
GMAIL_TOKEN_FILE = os.getenv("GMAIL_TOKEN_FILE", "token.json").strip()

CHECK_QUERY = os.getenv(
    "CHECK_QUERY",
    "newer_than:1d in:inbox -category:promotions"
).strip()

CHECK_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL_SECONDS", "120"))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.join(BASE_DIR, "runtime")
STATE_FILE = os.path.join(RUNTIME_DIR, "state.json")
SENT_EMAILS_FILE = os.path.join(RUNTIME_DIR, "sent_emails.json")

OLLAMA_ENABLED = os.getenv("OLLAMA_ENABLED", "true").strip().lower() in ("1", "true", "yes", "sim")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
# Preferências pessoais, fora do código: palavras extras para o filtro de regras
# (separadas por vírgula) e um texto extra para a instrução do Ollama.
EXTRA_KEYWORDS = [w.strip().lower() for w in os.getenv("EXTRA_KEYWORDS", "").split(",") if w.strip()]
ANALYSIS_CONTEXT = os.getenv("ANALYSIS_CONTEXT", "").strip()
OLLAMA_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "60"))
SKIPPED_EMAILS_FILE = os.path.join(RUNTIME_DIR, "skipped_emails.json")
