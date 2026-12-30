import pytest

import importance
from ollama_service import OllamaError


def email(**kw):
    base = {"from": "alguem@x.com", "subject": "Oi", "snippet": "Tudo bem?", "labelIds": []}
    return {**base, **kw}


ANALYSIS = {
    "important": True,
    "priority": "alta",
    "summary": "Fatura vence amanhã.",
    "actions": ["Pagar"],
    "deadline": "amanhã",
}


def test_rules_label_important():
    assert importance.is_important_email(email(labelIds=["IMPORTANT"]))


def test_rules_sender():
    assert importance.is_important_email(email(**{"from": "RH <rh@empresa.com>"}))


def test_rules_keyword():
    assert importance.is_important_email(email(subject="Fatura de março"))


def test_rules_not_important():
    assert not importance.is_important_email(email())


@pytest.fixture
def llm_on(monkeypatch):
    monkeypatch.setattr(importance, "OLLAMA_ENABLED", True)


def test_rules_reject_skips_llm(monkeypatch, llm_on):
    def boom(_):
        raise AssertionError("Ollama não deveria ser chamado")

    monkeypatch.setattr(importance, "analyze_email", boom)
    assert importance.evaluate_email(email()) is None


def test_llm_confirms_and_formats(monkeypatch, llm_on):
    monkeypatch.setattr(importance, "analyze_email", lambda e: ANALYSIS)
    text = importance.evaluate_email(email(subject="Fatura"))
    assert "Fatura vence amanhã." in text
    assert "ALTA" in text
    assert "Ações: Pagar" in text
    assert "Prazo: amanhã" in text


def test_llm_omits_empty_actions_and_deadline(monkeypatch, llm_on):
    analysis = {**ANALYSIS, "actions": [], "deadline": ""}
    monkeypatch.setattr(importance, "analyze_email", lambda e: analysis)
    text = importance.evaluate_email(email(subject="Fatura"))
    assert "Ações" not in text and "Prazo" not in text


def test_llm_rejects_email(monkeypatch, llm_on):
    monkeypatch.setattr(importance, "analyze_email", lambda e: {**ANALYSIS, "important": False})
    assert importance.evaluate_email(email(subject="Fatura")) is None


def test_fallback_when_ollama_fails(monkeypatch, llm_on):
    def fail(_):
        raise OllamaError("fora do ar")

    monkeypatch.setattr(importance, "analyze_email", fail)
    text = importance.evaluate_email(email(subject="Fatura urgente"))
    assert text is not None
    assert "Prioridade: ALTA" in text  # resumo por regras


def test_ollama_disabled_uses_rules(monkeypatch):
    monkeypatch.setattr(importance, "OLLAMA_ENABLED", False)
    monkeypatch.setattr(importance, "analyze_email", lambda e: pytest.fail("não deveria chamar"))
    assert "Categoria" in importance.evaluate_email(email(subject="Fatura"))


def test_whatsapp_message():
    msg = importance.build_whatsapp_summary(email(subject="Assunto X"), "RESUMO")
    assert "Assunto X" in msg and "RESUMO" in msg


def test_rules_extra_keywords(monkeypatch):
    monkeypatch.setattr(importance, "EXTRA_KEYWORDS", ["conta de luz"])
    assert importance.is_important_email(email(subject="Sua conta de luz chegou"))
    monkeypatch.setattr(importance, "EXTRA_KEYWORDS", [])
    assert not importance.is_important_email(email(subject="Sua conta de luz chegou"))
