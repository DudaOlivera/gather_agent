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

if (!/^\d{10,15}$/.test(TO)) {
  console.error("Defina WHATSAPP_TO no .env com DDI e DDD, ex.: 5511999999999");
  process.exit(1);
}

let ready = false;
let chatId = null;
let lastSentAt = 0;
let queue = Promise.resolve();

const client = new Client({
  authStrategy: new LocalAuth({ dataPath: ".wwebjs_auth" }),
  puppeteer: { headless: true, args: ["--no-sandbox"] },
});

client.on("qr", async (qr) => {
  console.log("Escaneie o QR code no WhatsApp: Aparelhos conectados > Conectar um aparelho");
  qrcodeTerminal.generate(qr, { small: true });
  await qrcode.toFile(QR_FILE, qr, { width: 400 });
  console.log(`QR code salvo também em ${QR_FILE}`);
});

client.on("authenticated", () => console.log("Autenticado."));
client.on("auth_failure", (msg) => console.error("Falha na autenticação:", msg));

// Compara números ignorando o 9 extra dos celulares brasileiros (55 + DDD + 9 + 8 dígitos).
function samePhone(a, b) {
  const norm = (n) => (n.length === 13 && n.startsWith("55") ? n.slice(0, 4) + n.slice(5) : n);
  return norm(a) === norm(b);
}

client.on("ready", async () => {
  const me = client.info.wid;
  if (samePhone(TO, me.user)) {
    // Mensagem para si mesmo: precisa ir para o ID da própria conta. O getNumberId
    // devolve um ID interno (@lid) e a mensagem não aparece na conversa "Você".
    chatId = me._serialized;
  } else {
    // getNumberId resolve o ID certo (no Brasil, alguns números não usam o 9 extra).
    const id = await client.getNumberId(TO);
    if (!id) {
      console.error(`O número ${TO} não tem WhatsApp. Confira WHATSAPP_TO.`);
      return;
    }
    chatId = id._serialized;
  }
  ready = true;
  fs.rmSync(QR_FILE, { force: true });
  const self = chatId === me._serialized ? " (conversa \"Você\")" : "";
  console.log(`WhatsApp pronto. Destino: ...${TO.slice(-4)}${self}`);
});

client.on("disconnected", (reason) => {
  ready = false;
  console.error("WhatsApp desconectado:", reason, "- reinicie o serviço.");
});

function sendQueued(text) {
  // Envia uma mensagem por vez, respeitando o intervalo mínimo.
  const job = queue.then(async () => {
    const wait = lastSentAt + MIN_GAP_MS - Date.now();
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    const msg = await client.sendMessage(chatId, text);
    lastSentAt = Date.now();
    return msg.id._serialized;
  });
  queue = job.catch(() => {});
  return job;
}

function reply(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    return reply(res, 200, { ok: true, ready });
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
    if (!ready) {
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
  client.initialize().catch((e) => {
    console.error("Não foi possível abrir o WhatsApp Web:", e.message || e);
    console.error("Se o erro persistir, o WhatsApp pode ter mudado e a biblioteca precisa ser atualizada.");
    process.exit(1);
  });
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, async () => {
    server.close();
    await client.destroy().catch(() => {});
    process.exit(0);
  });
}
