# Gather Agent

Agente que lê seus emails no Gmail, identifica os importantes, analisa cada um com um LLM local (Ollama) e envia o resumo pelo WhatsApp. Um bot no [Gather Town](https://www.gather.town/) mostra o que o agente está fazendo: enquanto o agente trabalha, a personagem anda das mesas grandes até a lousa da sala de reunião e senta; quando termina, ela volta.

## Demonstração

![A Agente IA sai das mesas grandes, vai até a lousa da sala de reunião, senta e volta quando termina](docs/demo-gather.gif)

*GIF acelerado em 2×. [Vídeo completo, 41 s](docs/demo-gather.mp4).*

Resultado no WhatsApp, com resumo, prioridade, ações e prazo de cada email:

![Duas mensagens do agente no WhatsApp: aluguel e conta de luz, ambas com prioridade alta](docs/whatsapp.png)

## Como funciona

```
Gmail ──► backend (Flask) ──► Ollama (análise) ──► whatsapp-web (Node) ──► WhatsApp
              │
              └─► runtime/state.json ──► gather-bot (Node) ──► Gather Town
```

1. O backend busca os emails recentes pela API do Gmail (somente leitura).
2. `importance.py` aplica as regras como filtro inicial: label `IMPORTANT`, remetente da lista ou palavras-chave (urgente, prazo, fatura, reunião etc.).
3. Os emails aprovados pelas regras vão para o Ollama (`ollama_service.py`), que devolve em JSON: se o email é importante, a prioridade (baixa, média ou alta), um resumo objetivo, as ações necessárias e o prazo, quando houver. Se o modelo considerar o email não importante, ele não é enviado.
   Se o Ollama estiver desligado, inacessível, sem o modelo ou responder algo inválido, o backend registra o erro no console e usa o resumo por regras de `ai_summary.py`. Após uma falha de conexão, o Ollama não é consultado por 60 s.
4. Os IDs enviados ficam em `runtime/sent_emails.json` e os descartados em `runtime/skipped_emails.json`, então nenhum email é analisado ou enviado duas vezes.
5. A cada etapa o backend grava `runtime/state.json` (`idle`, `working`, `error`). O `gather-bot` lê esse arquivo e anima a personagem no Gather.

## Estrutura

```
backend/       API Flask: Gmail, regras, Ollama e chamada ao whatsapp-web
gather-bot/    Bot Node.js que representa o estado no Gather Town
whatsapp-web/  Serviço Node.js que envia as mensagens pelo WhatsApp Web
```

## Requisitos

- Python 3.10+
- Node.js 18+
- Projeto no Google Cloud com a Gmail API ativada e um `credentials.json` (OAuth, app desktop)
- [Ollama](https://ollama.com) 0.5 ou mais novo, com um modelo baixado (ex.: `ollama pull llama3.2`). Opcional: sem ele, valem só as regras
- Uma conta de WhatsApp para enviar os alertas (de preferência um número secundário, veja [WhatsApp](#whatsapp))
- Espaço no Gather Town e API key

## Instalação

Cada pasta tem um `.env.example` com todas as variáveis e comentários. Copie para `.env` e preencha.

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Coloque o `credentials.json` em `backend/`. Na primeira execução, o navegador abre para você autorizar o acesso ao Gmail, e o `token.json` é criado.

O Ollama analisa apenas remetente, assunto, data e o trecho (`snippet`) de cada email, e tudo roda na sua máquina. Para marcar outros assuntos como importantes sem mexer no código, use `EXTRA_KEYWORDS` e `ANALYSIS_CONTEXT` no `.env`. O `.env.example` traz um exemplo com contas a pagar.

### WhatsApp

O serviço `whatsapp-web/` usa a biblioteca [whatsapp-web.js](https://wwebjs.dev), que controla um WhatsApp Web num Chromium invisível.

> Não é uma API oficial e vai contra os termos do WhatsApp: o número pode ser bloqueado. Para reduzir o risco, conecte um **número secundário** e mande os alertas para o seu número principal. O serviço só envia para o número fixo em `WHATSAPP_TO` e espera 3 s entre mensagens.

```bash
cd whatsapp-web
npm install
cp .env.example .env   # WHATSAPP_TO = número que recebe os alertas
npm start
```

Na primeira vez, o terminal mostra um QR code (também salvo em `whatsapp-web/qr.png`). No celular do número que vai **enviar**, abra WhatsApp > Aparelhos conectados > Conectar um aparelho e escaneie. A sessão fica em `whatsapp-web/.wwebjs_auth/` e as próximas execuções não pedem QR. Essa pasta dá acesso total à conta: não compartilhe nem versione.

Se a página do WhatsApp Web cair, o serviço reconecta sozinho com a sessão salva e tenta o envio de novo. `GET http://127.0.0.1:3001/health` mostra se ele está conectado (`"ready": true`).

### Gather bot

```bash
cd gather-bot
npm install
cp .env.example .env
```

Quando o backend começa a trabalhar, a personagem anda das mesas grandes até a lousa, fica alguns segundos virada para ela e senta na cabeceira da mesa de reunião. Quando o backend termina ou dá erro, ela volta para as mesas grandes. As três posições ficam em `GATHER_HOME`, `GATHER_BOARD` e `GATHER_SEAT`, no formato `x,y,direção`.

O caminho é calculado pelo mapa de colisões do Gather, desviando de paredes e móveis. Se uma posição configurada for parede ou móvel, o bot avisa no log e teleporta direto.

## Uso

Inicie os três processos, cada um no seu terminal:

```bash
cd whatsapp-web && npm start
cd gather-bot && npm start
cd backend && python app.py
```

Para processar os emails uma vez:

```bash
curl -X POST http://127.0.0.1:5000/run-once
```

A rota aceita só `POST`, porque envia mensagens. `GET http://127.0.0.1:5000/health` verifica se a API está no ar.

Para rodar continuamente, troque `app.run(...)` por `loop_forever()` no final de `app.py`.

## Personalização

- Remetentes importantes e palavras-chave fixas: `backend/importance.py`. Preferências pessoais, sem mexer no código: `EXTRA_KEYWORDS` e `ANALYSIS_CONTEXT` no `backend/.env`.
- Regras do resumo de fallback: `backend/ai_summary.py`.
- Instruções e campos da análise do LLM: `backend/ollama_service.py`.
- Posições da personagem: `gather-bot/.env`. Velocidade e pausa na lousa: `gather-bot/bot.js`.

## Segurança

Os serviços leem o `.env` só ao iniciar. Depois de editar, reinicie o serviço.

Não versione `.env`, `credentials.json`, `token.json`, `backend/runtime/*.json` nem `whatsapp-web/.wwebjs_auth/`. Todos estão no `.gitignore`.

## Licença

ISC
