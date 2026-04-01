/* ═══════════════════════════════════════════════════════════════
   INNOVALABS — Fábrica de Literatura Bíblica
   Dashboard Game Logic — Pixel-art Pokémon 8-bit Interface
   ═══════════════════════════════════════════════════════════════ */

"use strict";

// ── State ─────────────────────────────────────────────────────────────────────
const state = {
  ws: null,
  agents: [],
  pipelineRunning: false,
  bibleState: {},
  stories: [],
  eventLog: [],
  system: {},
  wsReconnectDelay: 2000,
};

// Agent metadata (sprite_id → display config)
const AGENT_META = {
  strategist: { icon: "📖", portrait: "🧙", phases: ["strategist"] },
  architect:  { icon: "📐", portrait: "🏗️", phases: ["architect"]  },
  writer:     { icon: "✍️", portrait: "🖊️",  phases: ["writer"]    },
  editor:     { icon: "📝", portrait: "✒️",  phases: ["editor"]    },
};

const PHASE_EMOJIS = {
  bible:      "📖",
  strategist: "🧠",
  architect:  "📐",
  writer:     "✍️",
  editor:     "📝",
  drive:      "☁️",
};

// ── WebSocket ─────────────────────────────────────────────────────────────────

function connectWS() {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const url = `${protocol}://${location.host}/ws`;
  state.ws = new WebSocket(url);

  state.ws.onopen = () => {
    logEvent("system", "🔌 WebSocket conectado");
    state.wsReconnectDelay = 2000;
  };

  state.ws.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      handleServerEvent(msg.event, msg.data);
    } catch (err) {
      console.error("WS parse error", err);
    }
  };

  state.ws.onclose = () => {
    logEvent("system", "⚠️ WebSocket desconectado — reconectando...");
    setTimeout(connectWS, state.wsReconnectDelay);
    state.wsReconnectDelay = Math.min(state.wsReconnectDelay * 1.5, 30000);
  };

  state.ws.onerror = (e) => console.error("WS error", e);
}

function sendWS(action, data = {}) {
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify({ action, ...data }));
  }
}

// ── Event handlers ────────────────────────────────────────────────────────────

function handleServerEvent(event, data) {
  switch (event) {
    case "init":
      if (data.agents) updateAgents(data.agents);
      if (data.pipeline_running !== undefined) updatePipelineState(data.pipeline_running);
      if (data.event_log) data.event_log.forEach(e => handleServerEvent(e.event, e.data));
      break;

    case "heartbeat":
    case "agents_update":
      if (data.agents) updateAgents(data.agents);
      if (data.system) updateSystemStats(data.system);
      if (data.pipeline_running !== undefined) updatePipelineState(data.pipeline_running);
      break;

    case "pipeline_start":
      updatePipelineState(true);
      logEvent(event, `▶ Pipeline iniciado${data.story_id ? ` [${data.story_id.slice(-8)}]` : ""}`);
      showDialog("SISTEMA", "El pipeline ha comenzado. Los agentes están despertando...", "🏭");
      activatePhase(null); // reset
      break;

    case "pipeline_done":
      updatePipelineState(false);
      donePhase("drive");
      logEvent(event, `✅ Historia completada: "${data.titulo || "?"}" (${data.elapsed_s}s)`);
      showDialog("SISTEMA", `Historia "${data.titulo}" completada en ${data.elapsed_s}s. ${data.chars} caracteres escritos.`, "📚");
      celebrate();
      loadStories();
      break;

    case "pipeline_error":
      updatePipelineState(false);
      logEvent(event, `❌ Error: ${data.error}`);
      showDialog("ERROR", `El pipeline falló: ${data.error}`, "💥");
      break;

    case "phase":
      activatePhase(data.phase);
      logEvent(event, `${PHASE_EMOJIS[data.phase] || "⚡"} Fase: ${data.phase}`);
      if (data.phase === "strategist") showAgentBubble("strategist", "Analizando versículos...");
      if (data.phase === "architect")  showAgentBubble("architect",  "Construyendo blueprint...");
      if (data.phase === "writer")     showAgentBubble("writer",     "Escribiendo prosa GGM...");
      if (data.phase === "editor")     showAgentBubble("editor",     "Editando y puliendo...");
      break;

    case "agent_done":
      donePhase(data.agent);
      logEvent(event, buildAgentDoneMsg(data));
      hideAgentBubble(data.agent);
      break;

    case "drive_done":
      donePhase("drive");
      logEvent(event, `☁️ Subido a Drive${data.url ? `: ${data.url.slice(0, 60)}...` : ""}`);
      break;

    case "story_completed":
      logEvent(event, `📖 Nueva historia: "${data.titulo}" — ${data.referencia}`);
      break;

    case "ack":
      break;

    default:
      // Don't render heartbeats in log
      if (event !== "heartbeat") logEvent(event, JSON.stringify(data));
  }
}

function buildAgentDoneMsg(data) {
  if (data.agent === "strategist") return `🧠 Teólogo: ${data.moraleja ? data.moraleja.slice(0, 60) + "…" : "listo"}`;
  if (data.agent === "architect")  return `📐 Arquitecto: "${data.titulo || "blueprint"}" listo`;
  if (data.agent === "writer")     return `✍️ Escritor: ${data.chapters || "?"} capítulos escritos`;
  if (data.agent === "editor")     return `📝 Editor: historia pulida`;
  return `✅ ${data.agent} completado`;
}

// ── UI Updates ────────────────────────────────────────────────────────────────

function updateAgents(agents) {
  state.agents = agents;
  updatePartyPanel(agents);

  // Update sprite states
  agents.forEach(agent => {
    const spriteId = agent.sprite_id;
    const spriteEl = document.getElementById(`sprite-${spriteId}`);
    if (!spriteEl) return;

    // Remove all state classes
    spriteEl.classList.remove("state-IDLE", "state-LOADING", "state-THINKING", "state-DONE", "state-ERROR");
    spriteEl.classList.add(`state-${agent.state}`);

    const bar = document.getElementById(`bar-${agent.agent_id.replace("ollama-0", spriteId)}`);
    updateStateBar(spriteId, agent.state);

    // Show thinking bubble if generating
    if (agent.state === "THINKING" && agent.current_task) {
      showAgentBubble(spriteId, agent.current_task);
    } else if (agent.state === "IDLE" || agent.state === "DONE") {
      hideAgentBubble(spriteId);
    }
  });
}

function updateStateBar(spriteId, agentState) {
  const bars = {
    theologian: "bar-strategist",
    architect: "bar-architect",
    writer: "bar-writer",
    editor: "bar-editor",
  };
  const barId = bars[spriteId];
  if (!barId) return;
  const bar = document.getElementById(barId);
  if (!bar) return;
  bar.className = "state-fill " + agentState.toLowerCase();
}

function updatePartyPanel(agents) {
  const container = document.getElementById("party-list");
  if (!container) return;

  const agentDefs = [
    { sprite_id: "theologian", label: "Teólogo",    icon: "📖" },
    { sprite_id: "architect",  label: "Arquitecto", icon: "📐" },
    { sprite_id: "writer",     label: "Escritor",   icon: "✍️" },
    { sprite_id: "editor",     label: "Editor",     icon: "📝" },
  ];

  container.innerHTML = "";
  agentDefs.forEach((def, i) => {
    const agent = agents[i] || {};
    const hpPercent = stateToPercent(agent.state);
    const hpColor = hpPercent > 60 ? "var(--hp-green)" : hpPercent > 30 ? "var(--hp-yellow)" : "var(--hp-red)";

    const el = document.createElement("div");
    el.className = "party-entry";
    el.innerHTML = `
      <div class="party-icon">${def.icon}</div>
      <div class="party-info">
        <div class="party-name">${def.label}</div>
        <div class="party-model">${agent.model || "—"}</div>
        <div class="party-task">${agent.current_task || stateLabel(agent.state)}</div>
      </div>
      <div class="party-hp-bar">
        <div class="party-hp-fill" style="width:${hpPercent}%;background:${hpColor}"></div>
      </div>
      <div class="party-tps">${agent.tokens_per_second ? agent.tokens_per_second.toFixed(1) + "t/s" : ""}</div>
    `;
    container.appendChild(el);
  });
}

function stateToPercent(s) {
  switch(s) {
    case "IDLE":     return 20;
    case "LOADING":  return 40;
    case "THINKING": return 70;
    case "DONE":     return 100;
    case "ERROR":    return 5;
    default:         return 0;
  }
}

function stateLabel(s) {
  switch(s) {
    case "IDLE":     return "En espera";
    case "LOADING":  return "Cargando modelo...";
    case "THINKING": return "Generando...";
    case "DONE":     return "Completado";
    case "ERROR":    return "Error";
    default:         return "—";
  }
}

function updateSystemStats(sys) {
  state.system = sys;
  document.getElementById("stat-ram").textContent =
    `RAM: ${sys.ram_used_gb}/${sys.ram_total_gb}GB (${sys.ram_percent}%)`;
  document.getElementById("stat-cpu").textContent =
    `CPU: ${sys.cpu_percent}%`;
}

function updatePipelineState(running) {
  state.pipelineRunning = running;
  const btnRun = document.getElementById("btn-run");
  const btnStop = document.getElementById("btn-stop");
  if (btnRun)  btnRun.disabled = running;
  if (btnStop) btnStop.disabled = !running;

  if (running) {
    document.getElementById("btn-run").classList.add("active");
  } else {
    document.getElementById("btn-run").classList.remove("active");
    // Reset pipeline phases
    document.querySelectorAll(".phase-step").forEach(el => {
      el.classList.remove("active");
    });
  }
}

// ── Pipeline phase tracker ────────────────────────────────────────────────────

function activatePhase(phaseName) {
  document.querySelectorAll(".phase-step").forEach(el => {
    el.classList.remove("active");
  });
  if (phaseName) {
    const el = document.getElementById(`phase-${phaseName}`);
    if (el) el.classList.add("active");
  }
}

function donePhase(phaseName) {
  const el = document.getElementById(`phase-${phaseName}`);
  if (el) {
    el.classList.remove("active");
    el.classList.add("done");
  }
}

// ── Dialog box ────────────────────────────────────────────────────────────────

let _dialogQueue = [];
let _dialogTyping = false;

function showDialog(speaker, text, portrait = "💬") {
  _dialogQueue.push({ speaker, text, portrait });
  if (!_dialogTyping) processDialogQueue();
}

async function processDialogQueue() {
  if (_dialogQueue.length === 0) { _dialogTyping = false; return; }
  _dialogTyping = true;
  const { speaker, text, portrait } = _dialogQueue.shift();

  document.getElementById("dialog-speaker").textContent = speaker;
  document.getElementById("active-portrait").textContent = portrait;

  const textEl = document.getElementById("dialog-text");
  textEl.textContent = "";

  // Typewriter effect
  for (const char of text) {
    textEl.textContent += char;
    await sleep(15);
  }

  // Auto-advance after 4s
  await sleep(4000);
  processDialogQueue();
}

// ── Agent bubbles ─────────────────────────────────────────────────────────────

function showAgentBubble(spriteId, text) {
  const bubble = document.getElementById(`bubble-${spriteId}`);
  if (!bubble) return;
  bubble.textContent = text.slice(0, 40);
  bubble.classList.remove("hidden");
}

function hideAgentBubble(spriteId) {
  const bubble = document.getElementById(`bubble-${spriteId}`);
  if (!bubble) return;
  bubble.classList.add("hidden");
}

// ── Battle log ────────────────────────────────────────────────────────────────

function logEvent(eventType, message) {
  const container = document.getElementById("log-entries");
  if (!container) return;

  const ts = new Date().toLocaleTimeString("es-CO", { hour12: false });
  const el = document.createElement("div");
  el.className = `log-entry ev-${eventType}`;
  el.textContent = `[${ts}] ${message}`;
  container.insertBefore(el, container.firstChild);

  // Keep last 100 entries
  while (container.children.length > 100) {
    container.removeChild(container.lastChild);
  }
}

// ── Stories panel ─────────────────────────────────────────────────────────────

async function loadStories() {
  try {
    const res = await fetch("/api/stories");
    const stories = await res.json();
    state.stories = stories;
    renderStories(stories);
    document.getElementById("stat-stories").textContent = `Historias: ${stories.length}`;
  } catch (e) {
    console.error("loadStories error", e);
  }
}

function renderStories(stories) {
  const container = document.getElementById("stories-list");
  if (!container) return;

  if (!stories.length) {
    container.innerHTML = '<div class="pixel-text small-text">No hay historias aún.</div>';
    return;
  }

  container.innerHTML = "";
  stories.slice(0, 15).forEach(s => {
    const el = document.createElement("div");
    el.className = "story-entry";
    el.onclick = () => viewStory(s.filename);
    el.innerHTML = `
      <div class="story-titulo">${s.titulo_obra || s.filename}</div>
      <div class="story-ref text-green">${s.referencia || "—"}</div>
      <div class="story-size text-dim">${s.size_kb}KB · ${s.fecha || "—"}</div>
    `;
    container.appendChild(el);
  });
}

async function viewStory(filename) {
  document.getElementById("modal-title").textContent = filename;
  document.getElementById("modal-body").textContent = "Cargando...";
  document.getElementById("story-modal").classList.remove("hidden");

  try {
    // The stories are on disk; load via a dedicated endpoint or show metadata
    const res = await fetch(`/api/stories`);
    const all = await res.json();
    const story = all.find(s => s.filename === filename);
    document.getElementById("modal-body").textContent = story
      ? JSON.stringify(story, null, 2)
      : "Historia no encontrada";
  } catch (e) {
    document.getElementById("modal-body").textContent = `Error: ${e.message}`;
  }
}

function closeModal() {
  document.getElementById("story-modal").classList.add("hidden");
}

// ── Memory panel ──────────────────────────────────────────────────────────────

async function loadMemory() {
  try {
    const res = await fetch("/api/memory");
    const entries = await res.json();
    if (!entries.length) {
      showDialog("MEMORIA", "No hay historias en la memoria narrativa aún.", "🧠");
      return;
    }
    const lines = entries.map(e =>
      `[${e.referencia}] ${e.moraleja.slice(0, 50)}…`
    ).join("\n");
    document.getElementById("modal-title").textContent = "MEMORIA DEL UNIVERSO";
    document.getElementById("modal-body").textContent = lines;
    document.getElementById("story-modal").classList.remove("hidden");
  } catch (e) {
    showDialog("ERROR", `No se pudo cargar la memoria: ${e.message}`, "💥");
  }
}

// ── Agents panel ──────────────────────────────────────────────────────────────

async function checkAgents() {
  try {
    const res = await fetch("/api/agents");
    const agents = await res.json();
    updateAgents(agents);
    showDialog("AGENTES", `${agents.length} agente(s) disponibles. Estados: ${agents.map(a => a.state).join(", ")}`, "🤖");
  } catch (e) {
    showDialog("ERROR", `Error al verificar agentes: ${e.message}`, "💥");
  }
}

// ── Pipeline controls ─────────────────────────────────────────────────────────

async function startPipeline() {
  if (state.pipelineRunning) return;
  try {
    const res = await fetch("/api/pipeline/run", { method: "POST" });
    const data = await res.json();
    if (!data.ok) {
      showDialog("ERROR", data.error || "No se pudo iniciar el pipeline.", "❌");
    } else {
      showDialog("SISTEMA", "Pipeline iniciado. Los agentes comenzarán a trabajar en momentos...", "⚡");
    }
  } catch (e) {
    showDialog("ERROR", `Error de red: ${e.message}`, "💥");
  }
}

async function stopPipeline() {
  if (!state.pipelineRunning) return;
  try {
    await fetch("/api/pipeline/stop", { method: "POST" });
    showDialog("SISTEMA", "Se envió señal de parada al pipeline.", "■");
  } catch (e) {
    showDialog("ERROR", `No se pudo detener: ${e.message}`, "💥");
  }
}

// ── Map canvas — Pokémon-style tile map ───────────────────────────────────────

function drawWorldMap() {
  const canvas = document.getElementById("map-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const TILE = 16;

  // Tile colors (simplified 8-bit palette)
  const tiles = {
    GRASS:  "#3a7d44",
    DARK:   "#2d5f34",
    STONE:  "#6b6b6b",
    WATER:  "#1a6b9a",
    SAND:   "#c8a96e",
    PATH:   "#8b7355",
    ALTAR:  "#c8d8e8",
    WALL:   "#4a3728",
  };

  // Map layout (8-bit chars)
  // G=grass, D=dark grass, S=stone, W=water, N=sand, P=path, A=altar, X=wall
  const MAP = [
    "XXXXXWWWWWSSSSSSSSSSSSSSSSSSSS",
    "XGGGDWWWWWSSSSSSSSSSSSSSSSSSSS",
    "XGDDGWWSSSSGGDDGGGGDDGGSSSSSS",
    "XGGGGNNSSGGGGGGGDDGGGGGNSSSSS",
    "XPPPPPPPGGGGGGGGGGGGGGGPSSSS",
    "WGPGGGGGDDDGGGPPPGGGGGGPSSS",
    "WGGPAAAPGGGGGPSGGGGGGGPPSSSS",
    "WGGGPPPGGGGGGSSGDDGGGPGSSSS",
    "WWGGGGGDDGGGGSSSGGGGGGGSSSS",
    "WWWGGGGGGGGGDSSSSGGGGGGSSS",
    "WWWWGGGGGGGGGSSSSSGGGGGDSS",
    "WWWWWGGGGDDGGGSSSSGGGGGSS",
    "WWWWWWWGGGGGGSSSSGGGGGSS",
    "WWWWWWWWGGGGSSSSGGGGGSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
    "XXXXXWWWWWSSSSSSSSSSSSSS",
  ];

  const tileMap = { G: tiles.GRASS, D: tiles.DARK, S: tiles.STONE, W: tiles.WATER, N: tiles.SAND, P: tiles.PATH, A: tiles.ALTAR, X: tiles.WALL };

  // Draw tiles
  MAP.forEach((row, y) => {
    for (let x = 0; x < row.length && x * TILE < W; x++) {
      const ch = row[x];
      ctx.fillStyle = tileMap[ch] || tiles.GRASS;
      ctx.fillRect(x * TILE, y * TILE, TILE, TILE);

      // Grid lines (subtle)
      ctx.strokeStyle = "rgba(0,0,0,0.15)";
      ctx.lineWidth = 0.5;
      ctx.strokeRect(x * TILE, y * TILE, TILE, TILE);
    }
  });

  // Draw decorative elements
  drawMapDecor(ctx, W, H, TILE);
}

function drawMapDecor(ctx, W, H, T) {
  // Crosses / altars
  const altars = [[6, 6], [6, 7]];
  altars.forEach(([gx, gy]) => {
    ctx.fillStyle = "#c8d8e8";
    ctx.fillRect(gx * T, gy * T, T, T);
    ctx.fillStyle = "#2c3e50";
    ctx.fillRect(gx * T + 6, gy * T + 2, 4, 12);  // vertical
    ctx.fillRect(gx * T + 2, gy * T + 5, 12, 4);  // horizontal
  });

  // Water sparkles animation
  // (static for now — JS animation would need requestAnimationFrame)

  // Draw "SAGRADAS ESCRITURAS" text as 8-bit sign
  ctx.fillStyle = "#c8a96e";
  ctx.fillRect(4 * T, 14 * T, 8 * T, 2 * T);
  ctx.fillStyle = "#4a3728";
  ctx.font = "6px 'Press Start 2P', monospace";
  ctx.textAlign = "center";
  ctx.fillText("BIBLIA", 8 * T, 14 * T + 11);
  ctx.fillText("SSE 1569", 8 * T, 14 * T + 21);
  ctx.textAlign = "left";
}

// ── Status polling ────────────────────────────────────────────────────────────

async function pollStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    if (data.agents) updateAgents(data.agents);
    if (data.system) updateSystemStats(data.system);
    if (data.bible_state) updateBibleTracker(data.bible_state, data.story_count);
    updatePipelineState(data.pipeline_running || false);
  } catch (e) {
    console.warn("Status poll failed:", e);
  }
}

function updateBibleTracker(bs, storyCount) {
  state.bibleState = bs;
  // Map book index to readable reference
  const BOOKS = ["Proverbs","Psalms","Genesis","Exodus","Leviticus","Numbers",
    "Deuteronomy","Joshua","Judges","Ruth","1Samuel","2Samuel"];
  const book = BOOKS[bs.book_index] || `Book ${bs.book_index}`;
  const ref = `${book} ${bs.chapter}:${bs.verse_start}`;
  document.getElementById("bible-ref").textContent = ref;
  document.getElementById("bible-info").textContent = `Total generadas: ${bs.total_generated}`;
  document.getElementById("stat-stories").textContent = `Historias: ${storyCount || 0}`;

  // Progress bar: rough estimate
  const totalBooks = 66;
  const pct = Math.min(100, (bs.book_index / totalBooks) * 100);
  document.getElementById("bible-progress-fill").style.width = `${pct}%`;
}

// ── Celebrations ──────────────────────────────────────────────────────────────

function celebrate() {
  // Flash the border gold
  const container = document.getElementById("game-container");
  container.style.border = "3px solid var(--accent-gold)";
  container.style.boxShadow = "0 0 20px var(--accent-gold)";
  setTimeout(() => {
    container.style.border = "";
    container.style.boxShadow = "";
  }, 3000);
}

// ── Sprite click handlers ─────────────────────────────────────────────────────

function setupSpriteClicks() {
  document.querySelectorAll(".agent-sprite").forEach(sprite => {
    sprite.addEventListener("click", () => {
      const agentKey = sprite.dataset.agent;
      const agent = state.agents.find(a => a.sprite_id === agentKey);
      if (!agent) return;

      const info = [
        `Modelo: ${agent.model || "—"}`,
        `Estado: ${stateLabel(agent.state)}`,
        `Tarea: ${agent.current_task || "Ninguna"}`,
        agent.tokens_per_second ? `Velocidad: ${agent.tokens_per_second.toFixed(1)} t/s` : "",
        agent.last_response_ms ? `Última respuesta: ${Math.round(agent.last_response_ms)}ms` : "",
      ].filter(Boolean).join("\n");

      const meta = AGENT_META[agentKey] || {};
      showDialog(agent.display_name || agentKey, info, meta.portrait || "🤖");
    });
  });
}

// ── Keyboard shortcuts ────────────────────────────────────────────────────────

document.addEventListener("keydown", e => {
  if (e.key === "Enter" && !state.pipelineRunning) startPipeline();
  if (e.key === "Escape") closeModal();
  if (e.key === "r" || e.key === "R") { loadStories(); pollStatus(); }
});

// ── Utilities ─────────────────────────────────────────────────────────────────

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

// ── Init ──────────────────────────────────────────────────────────────────────

async function init() {
  drawWorldMap();
  setupSpriteClicks();
  connectWS();
  await pollStatus();
  await loadStories();

  // Periodic refresh fallback (in case WS misses updates)
  setInterval(pollStatus, 10000);
  setInterval(loadStories, 60000);

  showDialog(
    "INNOVALABS",
    "Bienvenido a la Fábrica de Literatura Bíblica.\nPresiona ENTER o el botón NUEVA HISTORIA para comenzar.",
    "⛪"
  );
}

document.addEventListener("DOMContentLoaded", init);
