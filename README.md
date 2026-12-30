# Gather Agent

Agente que lê seus emails no Gmail, identifica os importantes, analisa cada um com um LLM local (Ollama) e envia o resumo por Telegram ou WhatsApp. Um bot no [Gather Town](https://www.gather.town/) mostra o que o agente está fazendo: enquanto o agente trabalha, a personagem anda das mesas grandes até a lousa da sala de reunião e senta; quando termina, ela volta.

## Demonstração

![A Agente IA sai das mesas grandes, vai até a lousa da sala de reunião, senta e volta quando termina](docs/demo-gather.gif)

*GIF acelerado em 2×. [Vídeo completo, 41 s](docs/demo-gather.mp4).*

Resultado no WhatsApp, com resumo, prioridade, ações e prazo de cada email:

![Duas mensagens do agente no WhatsApp: aluguel e conta de luz, ambas com prioridade alta](docs/whatsapp.png)

## Como funciona

```
Gmail ──► backend (Flask) ──► Ollama (análise) ──► whatsapp-web (Node) ──► WhatsApp
                                                   (ou Telegram, CallMeBot, Twilio)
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
backend/       API Flask, integração com Gmail, Ollama e envio (Telegram, CallMeBot ou Twilio)
gather-bot/    Bot Node.js que representa o estado no Gather Town
whatsapp-web/  Serviço Node.js que envia as mensagens pelo WhatsApp Web
```

## Requisitos

- Python 3.10+
- Node.js 18+
- Projeto no Google Cloud com a Gmail API ativada e um `credentials.json` (OAuth, app desktop)
- [Ollama](https://ollama.com) instalado, com um modelo baixado (ex.: `ollama pull llama3.2`). Opcional: sem ele, valem só as regras
- Um canal de envio: WhatsApp Web (grátis, não oficial), bot do Telegram (grátis), [CallMeBot](https://www.callmebot.com/blog/free-api-whatsapp-messages/) (grátis, WhatsApp) ou conta Twilio paga (veja [Envio das mensagens](#envio-das-mensagens))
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
| `WHATSAPP_PROVIDER` | Canal de envio: `whatsappweb`, `telegram`, `callmebot` ou `twilio` | `twilio` |
| `WHATSAPP_WEB_URL` | Endereço do serviço `whatsapp-web` | `http://127.0.0.1:3001` |
| `TELEGRAM_BOT_TOKEN` | Token do bot, dado pelo @BotFather | |
| `TELEGRAM_CHAT_ID` | ID da sua conversa com o bot | |
| `CALLMEBOT_PHONE` | Seu número com DDI, ex. `+5511999999999` | |
| `CALLMEBOT_APIKEY` | API key recebida do CallMeBot | |
| `TWILIO_ACCOUNT_SID` | SID da conta Twilio | |
| `TWILIO_AUTH_TOKEN` | Token da Twilio | |
| `TWILIO_WHATSAPP_FROM` | Número de origem | `whatsapp:+14155238886` |
| `TWILIO_WHATSAPP_TO` | Seu número, ex. `whatsapp:+5511999999999` | |
| `GMAIL_CREDENTIALS_FILE` | Arquivo OAuth do Google | `credentials.json` |
| `GMAIL_TOKEN_FILE` | Token gerado após o login | `token.json` |
| `CHECK_QUERY` | Busca do Gmail | `newer_than:1d in:inbox -category:promotions` |
| `CHECK_INTERVAL_SECONDS` | Intervalo do modo loop | `120` |
| `EXTRA_KEYWORDS` | Palavras extras que contam como importantes no filtro de regras, separadas por vírgula. Ex.: `boleto,conta de luz,vencimento` | vazio |
| `ANALYSIS_CONTEXT` | Texto extra com as suas preferências para o Ollama. Ex.: `Contas a pagar são important=true. Destaque o valor e o vencimento.` | vazio |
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

| `GATHER_HOME` | Descanso, `x,y,direção` (padrão `28,22,down`, cadeira das mesas grandes) |
| `GATHER_BOARD` | Em frente à lousa da sala de reunião (padrão `38,18,up`) |
| `GATHER_SEAT` | Assento depois da lousa (padrão `38,19,down`, cabeceira da mesa de reunião) |

Quando o backend começa a trabalhar (`working` ou `sending`), o bot anda das mesas grandes até a lousa, fica alguns segundos virado para ela e senta na cabeceira da mesa de reunião. Quando o backend termina ou dá erro, ele volta para as mesas grandes. Se o backend terminar antes de ele chegar à lousa, ele completa a ida e a pausa antes de voltar.

O caminho é calculado pelo mapa de colisões do Gather, desviando de paredes e móveis. Se uma posição configurada for parede ou móvel, o bot avisa no log e teleporta direto.

## Envio das mensagens

O canal é escolhido em `WHATSAPP_PROVIDER`. O nome da variável ficou do tempo em que só havia WhatsApp.

**WhatsApp Web (`whatsappweb`).** Grátis. O serviço `whatsapp-web/` usa a biblioteca [whatsapp-web.js](https://wwebjs.dev), que controla um WhatsApp Web num Chromium invisível.

> Não é uma API oficial e vai contra os termos do WhatsApp: o número pode ser bloqueado. Para reduzir o risco, conecte um **número secundário** e mande os alertas para o seu número principal. O serviço só envia para o número fixo em `WHATSAPP_TO` e espera 3 s entre mensagens.

```bash
cd whatsapp-web
npm install
cp .env.example .env   # WHATSAPP_TO=5511999999999 (quem recebe os alertas)
npm start
```

Na primeira vez, o terminal mostra um QR code (também salvo em `whatsapp-web/qr.png`). No celular do número que vai **enviar**, abra WhatsApp > Aparelhos conectados > Conectar um aparelho e escaneie. A sessão fica em `whatsapp-web/.wwebjs_auth/` e as próximas execuções não pedem QR. Essa pasta dá acesso total à conta: não compartilhe nem versione.

`GET http://127.0.0.1:3001/health` mostra se o WhatsApp está conectado (`"ready": true`).

**Telegram.** Grátis, oficial e sem limite prático para uso pessoal.

1. No Telegram, abra o [@BotFather](https://t.me/BotFather), mande `/newbot` e escolha nome e usuário do bot.
2. Copie o token que ele devolve para `TELEGRAM_BOT_TOKEN`.
3. Abra a conversa com o seu bot e mande qualquer mensagem.
4. Acesse `https://api.telegram.org/bot<TOKEN>/getUpdates` e copie o número em `"chat":{"id":...}` para `TELEGRAM_CHAT_ID`.

Se a formatação em negrito falhar por causa de `*` ou `_` no assunto do email, a mensagem é reenviada como texto puro.

**CallMeBot (WhatsApp).** Grátis, envia mensagens só para o seu próprio número. Às vezes o serviço fica lotado e não aceita cadastros novos por alguns dias.

1. Abra a [página da API](https://www.callmebot.com/blog/free-api-whatsapp-messages/) e adicione o número do bot que aparece lá aos seus contatos. O número muda de tempos em tempos.
2. Mande pelo WhatsApp a mensagem `I allow callmebot to send me messages` para esse contato.
3. O bot responde com a sua API key. Preencha `CALLMEBOT_PHONE` e `CALLMEBOT_APIKEY` no `.env`.

O CallMeBot é um serviço gratuito de terceiros, sem garantia de disponibilidade.

**Twilio.** A conta trial não serve: no fluxo de teste do WhatsApp ela só aceita templates prontos do Twilio (`ContentSid`) e recusa o texto do agente com o erro `21654`. É preciso fazer upgrade da conta. Mesmo assim, o WhatsApp só aceita texto livre se você tiver mandado mensagem ao número nas últimas 24 horas.

## Uso

Inicie os três processos, cada um no seu terminal: `whatsapp-web` (se usar esse canal), `gather-bot` e o backend.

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

- Remetentes importantes e palavras-chave fixas: `backend/importance.py`. Preferências pessoais, sem mexer no código: `EXTRA_KEYWORDS` e `ANALYSIS_CONTEXT` no `backend/.env`.
- Regras do resumo de fallback: `backend/ai_summary.py`.
- Instruções e campos da análise do LLM: `backend/ollama_service.py`.
- Posições do bot: `GATHER_HOME`, `GATHER_BOARD` e `GATHER_SEAT` no `gather-bot/.env`. Velocidade e pausa na lousa: `gather-bot/bot.js`.

## Segurança

O backend lê o `.env` só ao iniciar. Depois de editá-lo, reinicie o `python app.py`.

Não versione `.env`, `credentials.json`, `token.json` nem `backend/runtime/*.json`. Todos estão no `.gitignore`.

## Licença

ISC
