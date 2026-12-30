import fs from "fs";
import dotenv from "dotenv";
import WebSocket from "isomorphic-ws";
import { Game } from "@gathertown/gather-game-client";

// O cliente do Gather espera um WebSocket global (ausente no Node).
global.WebSocket = WebSocket;

dotenv.config();

const SPACE_ID = process.env.GATHER_SPACE_ID;
const API_KEY = process.env.GATHER_API_KEY;
const MAP_ID = process.env.GATHER_MAP_ID;
const BOT_NAME = process.env.BOT_NAME || "Agente IA";
const STATE_FILE = process.env.STATE_FILE || "../backend/runtime/state.json";

if (!SPACE_ID || !API_KEY || !MAP_ID) {
  console.error("Faltam variáveis no .env do gather-bot.");
  console.error("Verifique: GATHER_SPACE_ID, GATHER_API_KEY, GATHER_MAP_ID");
  process.exit(1);
}

// =========================
// POSIÇÕES
// =========================

// Lê "x,y" ou "x,y,direção" do .env (direção: up, down, left, right).
function parseSpot(value, fallback) {
  const match = /^\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(up|down|left|right)\s*)?$/i.exec(value || "");
  if (!match) return fallback;
  return {
    x: Number(match[1]),
    y: Number(match[2]),
    facing: (match[3] || fallback.facing).toLowerCase(),
  };
}

// Descanso: cadeira das mesas grandes. Lousa: em frente a ela, na sala de reunião.
// Assento: cabeceira da mesa de reunião, onde senta depois da lousa.
const HOME = parseSpot(process.env.GATHER_HOME, { x: 28, y: 22, facing: "down" });
const BOARD = parseSpot(process.env.GATHER_BOARD, { x: 38, y: 18, facing: "up" });
const SEAT = parseSpot(process.env.GATHER_SEAT, { x: 38, y: 19, facing: "down" });

// Direções de movimento do Gather e o deslocamento de cada uma.
// O servidor ignora a direção do teleport, então o bot anda com move(),
// que anima a caminhada e deixa a personagem virada para onde andou.
const MOVE = { left: 0, right: 1, up: 2, down: 3 };
const DELTA = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] };

// tempos
const TICK_MS = 1800; // leitura do state.json
const STEP_MS = 300; // um quadrado por passo ao andar
const BOARD_PAUSE_MS = 6000; // tempo parada na lousa antes de sentar

// =========================
// CONTROLE
// =========================

const game = new Game(SPACE_ID, () => Promise.resolve({ apiKey: API_KEY }));

let npcEntered = false;
let currentStatus = null;
let currentDetail = null;

let position = { x: HOME.x, y: HOME.y };
let goal = "home"; // home | board | seat
let walkTimer = null;
let pauseTimer = null;
let visitingBoard = false; // ida à lousa em andamento: termina antes de voltar
let backendWorking = false;

function readState() {
  try {
    const raw = fs.readFileSync(STATE_FILE, "utf-8");
    return JSON.parse(raw);
  } catch (error) {
    console.log("Erro lendo state.json:", error.message);
    return { status: "idle", detail: "Sem estado" };
  }
}

function safeTeleport(point) {
  try {
    game.teleport(MAP_ID, point.x, point.y);
    position = { x: point.x, y: point.y };
  } catch (error) {
    console.log("Erro ao teleportar:", error.message);
  }
}

function safeMove(dir) {
  try {
    game.move(MOVE[dir]);
  } catch (error) {
    console.log("Erro ao mover:", error.message);
  }
}

// Posição real do NPC, segundo o servidor.
function syncPosition() {
  const me = game.getMyPlayer?.();
  if (me && me.map === MAP_ID) position = { x: me.x, y: me.y };
}

function isBlocked(x, y) {
  const map = game.partialMaps?.[MAP_ID];
  const [width, height] = map?.dimensions || [0, 0];
  if (x < 0 || y < 0 || x >= width || y >= height) return true;
  return Boolean(map?.collisions?.[y]?.[x]);
}

// Caminho mais curto (busca em largura) desviando de paredes e móveis.
// Devolve os quadrados até o destino, sem incluir o ponto de partida.
function findPath(from, to) {
  const map = game.partialMaps?.[MAP_ID];
  if (!map?.collisions) return [to];
  if (isBlocked(to.x, to.y)) {
    console.log(`Atenção: ${to.x},${to.y} é parede ou móvel no mapa. Teleportando direto.`);
    return [to];
  }

  const key = (p) => `${p.x},${p.y}`;
  const cameFrom = new Map([[key(from), null]]);
  const queue = [from];

  while (queue.length) {
    const current = queue.shift();
    if (current.x === to.x && current.y === to.y) {
      const path = [];
      for (let p = current; p && key(p) !== key(from); p = cameFrom.get(key(p))) path.unshift(p);
      return path;
    }
    for (const [dx, dy] of Object.values(DELTA)) {
      const next = { x: current.x + dx, y: current.y + dy };
      if (!cameFrom.has(key(next)) && !isBlocked(next.x, next.y)) {
        cameFrom.set(key(next), current);
        queue.push(next);
      }
    }
  }

  console.log(`Sem caminho até ${to.x},${to.y}. Teleportando direto.`);
  return [to];
}

function directionOf(from, to) {
  if (to.x > from.x) return "right";
  if (to.x < from.x) return "left";
  if (to.y < from.y) return "up";
  return "down";
}

function stopWalking() {
  clearInterval(walkTimer);
  clearTimeout(walkTimer);
  walkTimer = null;
}

// Vira para `dir` sem sair do lugar. Com bloqueio à frente, move() só vira.
// Com chão livre, recua um quadrado e dá o último passo andando.
function face(dir) {
  const [dx, dy] = DELTA[dir];
  if (isBlocked(position.x + dx, position.y + dy)) {
    safeMove(dir);
    return;
  }
  const behind = { x: position.x - dx, y: position.y - dy };
  if (isBlocked(behind.x, behind.y)) return;
  const spot = { ...position };
  safeTeleport(behind);
  walkTimer = setTimeout(() => {
    safeMove(dir);
    position = spot;
  }, STEP_MS);
}

// Anda até `spot`, um quadrado por vez, vira para spot.facing e chama onArrive.
function walkTo(spot, label, onArrive) {
  stopWalking();
  syncPosition();
  const path = findPath(position, spot);
  console.log(`Indo para ${label} (${spot.x},${spot.y}) em ${path.length} passo(s)`);

  let lastDir = null;
  walkTimer = setInterval(() => {
    const next = path.shift();
    if (!next) {
      stopWalking();
      if (lastDir !== spot.facing) face(spot.facing);
      console.log(`Chegou: ${label}`);
      onArrive?.();
      return;
    }
    if (Math.abs(next.x - position.x) + Math.abs(next.y - position.y) === 1) {
      lastDir = directionOf(position, next);
      safeMove(lastDir);
      position = next;
    } else {
      // Fora de alcance de um passo (ex.: sem mapa de colisões): teleporta.
      safeTeleport(next);
      lastDir = null;
    }
  }, STEP_MS);
}

function goHome() {
  if (goal === "home") return;
  goal = "home";
  clearTimeout(pauseTimer);
  walkTo(HOME, "mesa grande");
}

// Lousa e, depois de uma pausa, o assento. Se o backend já terminou, volta para casa.
function goToBoard() {
  if (goal !== "home") return;
  goal = "board";
  visitingBoard = true;
  walkTo(BOARD, "lousa", () => {
    pauseTimer = setTimeout(() => {
      visitingBoard = false;
      if (backendWorking) {
        goal = "seat";
        walkTo(SEAT, "assento da mesa de reunião");
      } else {
        goHome();
      }
    }, BOARD_PAUSE_MS);
  });
}

function setBotVisual(status, detail = "") {
  const displayName =
    status === "working"
      ? "Agente IA - trabalhando"
      : status === "sending"
      ? "Agente IA - enviando"
      : status === "error"
      ? "Agente IA - erro"
      : BOT_NAME;

  const statusText =
    status === "working"
      ? "🤖 Lendo emails..."
      : status === "sending"
      ? "📤 Enviando WhatsApp..."
      : status === "error"
      ? "❌ Erro ao processar"
      : "✅ Aguardando";

  // O detalhe técnico do erro fica só no log, não aparece no Gather.
  const shownDetail = status === "error" ? "" : detail;

  try {
    if (typeof game.setName === "function") {
      game.setName(displayName);
    }

    if (typeof game.setTextStatus === "function") {
      game.setTextStatus(shownDetail ? `${statusText} ${shownDetail}` : statusText);
    }
  } catch (error) {
    console.log("Não consegui atualizar visual:", error.message);
  }

  console.log("Visual:", displayName, "|", statusText, "|", detail);
}

game.subscribeToConnection((connected) => {
  console.log("Conectado:", connected);

  if (connected && !npcEntered) {
    npcEntered = true;

    console.log("Entrando como NPC...");
    game.enter({
      isNpc: true,
      name: BOT_NAME,
      map: MAP_ID,
      x: HOME.x,
      y: HOME.y,
    });

    setTimeout(() => {
      safeTeleport(HOME);
      setTimeout(() => face(HOME.facing), STEP_MS);
      console.log(
        `Mesa grande (${HOME.x},${HOME.y}) | lousa (${BOARD.x},${BOARD.y}) | assento (${SEAT.x},${SEAT.y})`
      );
      console.log("Monitorando estado do backend...");

      setInterval(() => {
        const state = readState();
        const status = state.status || "idle";
        const detail = state.detail || "";

        if (status !== currentStatus || detail !== currentDetail) {
          currentStatus = status;
          currentDetail = detail;
          console.log("Estado atual:", status, "-", detail);
          setBotVisual(status, detail);
        }

        backendWorking = status === "working" || status === "sending";
        if (backendWorking) {
          goToBoard();
        } else if (!visitingBoard) {
          goHome();
        }
      }, TICK_MS);
    }, 3000);
  }
});

game.connect();
