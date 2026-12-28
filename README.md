# Gather Agent

Agente que lê seus emails no Gmail, identifica os importantes, analisa cada um com um LLM local (Ollama) e envia o resumo por WhatsApp. Um bot no [Gather Town](https://www.gather.town/) mostra o que o agente está fazendo: ele caminha do sofá até a lousa quando está trabalhando e volta quando termina.

## Como funciona

```
Gmail ──► backend (Flask) ──► Ollama (análise) ──► Twilio (WhatsApp)
              │
              └─► runtime/state.json ──► gather-bot (Node) ──► Gather Town
```

1. O backend busca os emails recentes pela API do Gmail (somente leitura).
2. `importance.py` aplica as regras como filtro inicial: label `IMPORTANT`, remetente da lista ou palavras-chave (urgente, prazo, fatura, reunião etc.).
3. Os emails aprovados pelas regras vão para o Ollama (`ollama_service.py`), que devolve em JSON: se o email é importante, a prioridade (baixa, média ou alta), um resumo objetivo, as ações necessárias e o prazo, quando houver. Se o modelo considerar o email não importante, ele não é enviado.
   Se o Ollama estiver desligado, inacessível, sem o modelo ou responder algo inválido, o backend registra o erro no console e usa o resumo por regras de `ai_summary.py`. Após uma falha de conexão, o Ollama não é consultado por 60 s.
4. Os IDs enviados ficam em `runtime/sent_emails.json` e os descartados em `runtime/skipped_emails.json`, então nenhum email é analisado ou enviado duas vezes.
5. A cada etapa o backend grava `runtime/state.json` (`idle`, `working`, `error`). O `gather-bot` lê esse arquivo e anima o personagem no Gather.

## Estrutura

```
backend/       API Flask, integração com Gmail, Ollama e Twilio
gather-bot/    Bot Node.js que representa o estado no Gather Town
```

## Requisitos

- Python 3.10+
- Node.js 18+
- Projeto no Google Cloud com a Gmail API ativada e um `credentials.json` (OAuth, app desktop)
- [Ollama](https://ollama.com) instalado, com um modelo baixado (ex.: `ollama pull llama3.2`). Opcional: sem ele, valem só as regras
- Conta Twilio com WhatsApp (sandbox serve para testar)
- Espaço no Gather Town e API key

## Instalação

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Preencha o `.env`:

| Variável | Descrição | Padrão |
|---|---|---|
| `TWILIO_ACCOUNT_SID` | SID da conta Twilio | |
| `TWILIO_AUTH_TOKEN` | Token da Twilio | |
| `TWILIO_WHATSAPP_FROM` | Número de origem | `whatsapp:+14155238886` |
| `TWILIO_WHATSAPP_TO` | Seu número, ex. `whatsapp:+5511999999999` | |
| `GMAIL_CREDENTIALS_FILE` | Arquivo OAuth do Google | `credentials.json` |
| `GMAIL_TOKEN_FILE` | Token gerado após o login | `token.json` |
| `CHECK_QUERY` | Busca do Gmail | `newer_than:1d in:inbox -category:promotions -category:social` |
| `CHECK_INTERVAL_SECONDS` | Intervalo do modo loop | `120` |
| `OLLAMA_ENABLED` | `false` desativa o LLM e usa só as regras | `true` |
| `OLLAMA_URL` | Endereço do servidor Ollama | `http://localhost:11434` |
| `OLLAMA_MODEL` | Modelo usado na análise | `llama3.2` |
| `OLLAMA_TIMEOUT_SECONDS` | Tempo máximo de espera por resposta | `60` |

O Ollama analisa apenas remetente, assunto, data e o trecho (`snippet`) do email, e tudo roda na sua máquina. Use um modelo que suporte saída estruturada (Ollama 0.5 ou mais novo).

Coloque o `credentials.json` em `backend/`. Na primeira execução o navegador abre para você autorizar o acesso, e o `token.json` é criado.

### Gather bot

```bash
cd gather-bot
npm install
cp .env.example .env
```

| Variável | Descrição |
|---|---|
| `GATHER_API_KEY` | API key do Gather |
| `GATHER_SPACE_ID` | ID do espaço, no formato `ID\nome` |
| `GATHER_MAP_ID` | Mapa onde o bot entra (ex.: `office-main`) |
| `BOT_NAME` | Nome exibido do bot |
| `STATE_FILE` | Caminho do `state.json` do backend (padrão `../backend/runtime/state.json`) |

As posições do sofá e da lousa estão fixas no topo de `bot.js`. Ajuste-as ao seu mapa.

## Uso

Backend:

```bash
cd backend
python app.py
```

- `GET http://127.0.0.1:5000/health` verifica se a API está no ar.
- `GET http://127.0.0.1:5000/run-once` processa os emails uma vez.

Para rodar continuamente, troque `app.run(...)` por `loop_forever()` no final de `app.py`.

Bot:

```bash
cd gather-bot
npm start
```

## Personalização

- Remetentes importantes e palavras-chave: `backend/importance.py`.
- Regras do resumo de fallback: `backend/ai_summary.py`.
- Instruções e campos da análise do LLM: `backend/ollama_service.py`.
- Rotas e tempos da animação: `gather-bot/bot.js`.

## Segurança

Não versione `.env`, `credentials.json`, `token.json` nem `backend/runtime/*.json`. Todos estão no `.gitignore`.

## Licença

ISC
