// Serviço local que envia mensagens pelo WhatsApp Web (whatsapp-web.js).
// O backend Python chama POST /send. O destinatário é fixo (WHATSAPP_TO),
// então este serviço só consegue mandar mensagens para o seu próprio número.
import fs from "fs";
import http from "http";
import dotenv from "dotenv";
import qrcode from "qrcode";
import qrcodeTerminal from "qrcode-terminal";
import pkg from "whatsapp-web.js";

const { Client, LocalAuth } = pkg;
dotenv.config();

const TO = (process.env.WHATSAPP_TO || "").replace(/\D/g, "");
const HOST = "127.0.0.1"; // só aceita conexões desta máquina
const PORT = Number(process.env.PORT || 3001);
const QR_FILE = "qr.png";
const MAX_TEXT = 4000;
const MIN_GAP_MS = 3000; // intervalo mínimo entre mensagens, para não parecer spam
const READY_TIMEOUT_MS = 90000; // espera máxima pela reconexão
const HEALTH_TIMEOUT_MS = 5000;

// Erros que indicam que a página do WhatsApp Web morreu (recarregou ou fechou).
const PAGE_GONE = /detached Frame|Session closed|Target closed|Execution context was destroyed|Protocol error/i;

if (!/^\d{10,15}$/.test(TO)) {
  console.error("Defina WHATSAPP_TO no .env com DDI e DDD, ex.: 5511999999999");
  process.exit(1);
}

let client = null;
let ready = false;
let chatId = null;
let lastSentAt = 0;
let queue = Promise.resolve();
let restarting = null;

// Compara números ignorando o 9 extra dos celulares brasileiros (55 + DDD + 9 + 8 dígitos).
function samePhone(a, b) {
  const norm = (n) => (n.length === 13 && n.startsWith("55") ? n.slice(0, 4) + n.slice(5) : n);
  return norm(a) === norm(b);
}

function withTimeout(promise, ms, message) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(message)), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// Cria o cliente e liga os eventos. Resolve quando o WhatsApp fica pronto.
function startClient() {
  ready = false;
  client = new Client({
    authStrategy: new LocalAuth({ dataPath: ".wwebjs_auth" }),
    puppeteer: { headless: true, args: ["--no-sandbox"] },
  });

  const readyPromise = new Promise((resolve, reject) => {
    client.on("qr", async (qr) => {
      console.log("Escaneie o QR code no WhatsApp: Aparelhos conectados > Conectar um aparelho");
      qrcodeTerminal.generate(qr, { small: true });
      await qrcode.toFile(QR_FILE, qr, { width: 400 });
      console.log(`QR code salvo também em ${QR_FILE}`);
    });

    client.on("authenticated", () => console.log("Autenticado."));
    client.on("auth_failure", (msg) => {
      console.error("Falha na autenticação:", msg);
      reject(new Error(`Falha na autenticação: ${msg}`));
    });

    client.on("ready", async () => {
      try {
        const me = client.info.wid;
        if (samePhone(TO, me.user)) {
          // Mensagem para si mesmo: precisa ir para o ID da própria conta. O getNumberId
          // devolve um ID interno (@lid) e a mensagem não aparece na conversa "Você".
          chatId = me._serialized;
        } else {
          // getNumberId resolve o ID certo (no Brasil, alguns números não usam o 9 extra).
          const id = await client.getNumberId(TO);
          if (!id) throw new Error(`O número ${TO} não tem WhatsApp. Confira WHATSAPP_TO.`);
          chatId = id._serialized;
        }
        ready = true;
        fs.rmSync(QR_FILE, { force: true });
        const self = chatId === me._serialized ? " (conversa \"Você\")" : "";
        console.log(`WhatsApp pronto. Destino: ...${TO.slice(-4)}${self}`);
        resolve();
      } catch (e) {
        console.error(e.message);
        reject(e);
      }
    });

    client.on("disconnected", (reason) => {
      ready = false;
      console.error("WhatsApp desconectado:", reason);
    });
  });

  client.initialize().catch((e) => {
    console.error("Não foi possível abrir o WhatsApp Web:", e.message || e);
    console.error("Se o erro persistir, o WhatsApp pode ter mudado e a biblioteca precisa ser atualizada.");
  });
  return readyPromise;
}

// Fecha o navegador e abre de novo com a sessão salva (sem QR code).
function restartClient(reason) {
  if (!restarting) {
    console.error(`Reconectando o WhatsApp Web (${reason})...`);
    const old = client;
    ready = false;
    restarting = (async () => {
      await withTimeout(old.destroy(), 15000, "timeout ao fechar").catch(() => {});
      await withTimeout(startClient(), READY_TIMEOUT_MS, "o WhatsApp não reconectou a tempo");
    })().finally(() => {
      restarting = null;
    });
  }
  return restarting;
}

// Confere se a página ainda responde. Uma página morta derruba o "ready".
async function checkAlive() {
  if (!ready) return false;
  try {
    const state = await withTimeout(client.getState(), HEALTH_TIMEOUT_MS, "sem resposta");
    return state === "CONNECTED";
  } catch (e) {
    if (PAGE_GONE.test(e.message) || e.message === "sem resposta") {
      restartClient(e.message).catch((err) => console.error("Falha ao reconectar:", err.message));
    }
    return false;
  }
}

async function sendNow(text) {
  const wait = lastSentAt + MIN_GAP_MS - Date.now();
  if (wait > 0) await new Promise((r) => setTimeout(r, wait));
  const msg = await client.sendMessage(chatId, text);
  lastSentAt = Date.now();
  return msg.id._serialized;
}

function sendQueued(text) {
  // Envia uma mensagem por vez. Se a página morreu, reconecta e tenta mais uma vez.
  const job = queue.then(async () => {
    if (restarting) await restarting;
    try {
      return await sendNow(text);
    } catch (e) {
      if (!PAGE_GONE.test(e.message)) throw e;
      await restartClient(e.message);
      return await sendNow(text);
    }
  });
  queue = job.catch(() => {});
  return job;
}

function reply(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

const server = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    return reply(res, 200, { ok: true, ready: await checkAlive() });
  }
  if (req.method !== "POST" || req.url !== "/send") {
    return reply(res, 404, { ok: false, error: "Rota não encontrada" });
  }

  let raw = "";
  req.on("data", (chunk) => {
    raw += chunk;
    if (raw.length > MAX_TEXT * 4) req.destroy();
  });
  req.on("end", async () => {
    if (!ready && !restarting) {
      return reply(res, 503, { ok: false, error: "WhatsApp ainda não conectado" });
    }
    let text;
    try {
      text = JSON.parse(raw).text;
    } catch {
      return reply(res, 400, { ok: false, error: "JSON inválido" });
    }
    if (typeof text !== "string" || !text.trim() || text.length > MAX_TEXT) {
      return reply(res, 400, { ok: false, error: `Campo 'text' vazio ou acima de ${MAX_TEXT} caracteres` });
    }
    try {
      const id = await sendQueued(text);
      reply(res, 200, { ok: true, id });
    } catch (e) {
      console.error("Erro ao enviar:", e.message);
      reply(res, 502, { ok: false, error: `Falha no envio: ${e.message}` });
    }
  });
});

server.on("error", (e) => {
  if (e.code === "EADDRINUSE") {
    console.error(`A porta ${PORT} já está em uso: o serviço provavelmente já está rodando.`);
    console.error(`Confira com: curl http://${HOST}:${PORT}/health`);
  } else {
    console.error("Erro no servidor HTTP:", e.message);
  }
  process.exit(1);
});

// Só abre o WhatsApp depois de garantir a porta. Assim, uma segunda instância
// não usa a mesma sessão ao mesmo tempo que a primeira.
server.listen(PORT, HOST, () => {
  console.log(`Ouvindo em http://${HOST}:${PORT}`);
  startClient().catch(() => {});
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, async () => {
    server.close();
    await client?.destroy().catch(() => {});
    process.exit(0);
  });
}
