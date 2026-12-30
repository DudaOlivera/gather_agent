from ai_summary import summarize_email
from config import OLLAMA_ENABLED, EXTRA_KEYWORDS
from ollama_service import analyze_email, OllamaError

IMPORTANT_SENDERS = {
    "boss@empresa.com",
    "rh@empresa.com",
    "financeiro@empresa.com",
}

IMPORTANT_KEYWORDS = [
    "urgente",
    "important",
    "importante",
    "prazo",
    "deadline",
    "reunião",
    "meeting",
    "pagamento",
    "fatura",
    "invoice",
    "cliente",
    "aprovação",
    "approval",
]


def is_important_email(email_data: dict) -> bool:
    labels = set(email_data.get("labelIds", []))
    subject = (email_data.get("subject") or "").lower()
    sender = (email_data.get("from") or "").lower()
    snippet = (email_data.get("snippet") or "").lower()

    if "IMPORTANT" in labels:
        return True

    if any(s in sender for s in IMPORTANT_SENDERS):
        return True

    text = f"{subject} {snippet}"
    if any(word in text for word in IMPORTANT_KEYWORDS + EXTRA_KEYWORDS):
        return True

    return False


def _format_llm_summary(analysis: dict) -> str:
    lines = [
        f"🧠 Resumo: {analysis['summary']}",
        f"⚠ Prioridade: {analysis['priority'].upper()}",
    ]
    if analysis["actions"]:
        lines.append("👉 Ações: " + "; ".join(analysis["actions"]))
    if analysis["deadline"]:
        lines.append(f"⏰ Prazo: {analysis['deadline']}")
    return "\n".join(lines)


def evaluate_email(email_data: dict):
    """Retorna o texto de resumo se o email deve ser enviado, ou None se deve ser ignorado.

    As regras atuais são o filtro inicial. O Ollama, se disponível, confirma a
    importância e gera o resumo. Se falhar, o resumo por regras é usado.
    """
    if not is_important_email(email_data):
        return None
    if OLLAMA_ENABLED:
        try:
            analysis = analyze_email(email_data)
        except OllamaError as e:
            print(f"[ollama] {e} Usando regras como fallback.")
        else:
            if not analysis["important"]:
                return None
            return _format_llm_summary(analysis)
    return summarize_email(email_data)


def build_whatsapp_summary(email_data: dict, resumo: str) -> str:
    return (
        "📩 *Email importante encontrado*\n\n"
        f"*De:* {email_data.get('from', 'Desconhecido')}\n"
        f"*Assunto:* {email_data.get('subject', 'Sem assunto')}\n"
        f"*Resumo IA:* {resumo}\n"
    )
