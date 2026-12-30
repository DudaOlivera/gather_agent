import time
from flask import Flask, jsonify

from gmail_service import fetch_candidate_emails
from importance import evaluate_email, build_whatsapp_summary
from whatsapp_service import send_whatsapp_message
from state import ensure_runtime, write_state, read_sent_ids, add_sent_id
from config import CHECK_INTERVAL_SECONDS, SKIPPED_EMAILS_FILE

app = Flask(__name__)
ensure_runtime()


def process_once():
    sent_ids = read_sent_ids()
    skipped_ids = read_sent_ids(SKIPPED_EMAILS_FILE)
    write_state("working", "Lendo emails")
    import time
    time.sleep(5)

    emails = fetch_candidate_emails(max_results=10)

    important_new = []
    for email in emails:
        if email["id"] in sent_ids or email["id"] in skipped_ids:
            continue
        resumo = evaluate_email(email)
        if resumo is None:
            add_sent_id(email["id"], SKIPPED_EMAILS_FILE)
            continue
        important_new.append((email, resumo))

    if not important_new:
        write_state("idle", "Nenhum email importante novo")
        return {"sent": 0, "detail": "Nenhum email importante novo"}

    write_state("working", "Enviando para WhatsApp")
    time.sleep(5)
    
    sent_count = 0
    for email, resumo in important_new:
        text = build_whatsapp_summary(email, resumo)
        send_whatsapp_message(text)
        add_sent_id(email["id"])
        sent_count += 1

    write_state("idle", f"Concluído: {sent_count} enviados")
    return {"sent": sent_count, "detail": "Mensagens enviadas"}


@app.get("/health")
def health():
    return jsonify({"ok": True})


# POST, e não GET: a rota envia mensagens. Com GET, abrir o link no navegador,
# uma pré-visualização ou um robô de links já dispararia o envio.
@app.post("/run-once")
def run_once():
    try:
        result = process_once()
        return jsonify({"ok": True, **result})
    except Exception as e:
        write_state("error", str(e))
        return jsonify({"ok": False, "error": str(e)}), 500


def loop_forever():
    while True:
        try:
            process_once()
        except Exception as e:
            write_state("error", str(e))
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    print("1) Teste manual: curl -X POST http://127.0.0.1:5000/run-once")
    print("2) Para loop automático, troque app.run() por loop_forever()")
    app.run(host="127.0.0.1", port=5000, debug=True)