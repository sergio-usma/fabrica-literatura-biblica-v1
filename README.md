# INNOVALABS — Fábrica de Literatura Bíblica v4.0
### Python App — Refactorización profesional del workflow n8n

> Pipeline autónomo de generación de narrativas estilo **Gabriel García Márquez**
> inspiradas en las **Sagradas Escrituras (1569)**, con agentes IA sobre Ollama,
> sincronización con Google Sheets/Drive, y dashboard interactivo de pixel-art
> estilo Pokémon 8-bit.

---

## Índice

1. [¿Qué hace esta app?](#1-qué-hace-esta-app)
2. [Arquitectura](#2-arquitectura)
3. [Estructura de directorios](#3-estructura-de-directorios)
4. [Los agentes](#4-los-agentes)
5. [El pipeline](#5-el-pipeline)
6. [El dashboard](#6-el-dashboard)
7. [API REST](#7-api-rest)
8. [Configuración](#8-configuración)
9. [Inicio rápido](#9-inicio-rápido)
10. [Diferencias vs workflow n8n](#10-diferencias-vs-workflow-n8n)

---

## 1. ¿Qué hace esta app?

Cada 6 horas (configurable), el pipeline:

1. **Lee la Biblia** — avanza secuencialmente por los 66 libros (Proverbios → Apocalipsis), trayendo 10 versículos en la traducción Sagradas Escrituras 1569 vía GetBible API.
2. **Teólogo Narrativo** (mistral-nemo) — transforma los versículos en una premisa de realismo mágico latinoamericano: moraleja, escenario, personajes, elementos mágicos.
3. **Arquitecto** (deepseek-r1:8b) — construye un blueprint detallado de 12 capítulos con metadata para cómic, TTS y Stable Diffusion.
4. **Escritor** (gpt-oss:20b) — genera la prosa narrativa en chunks de 3 capítulos (respeta el presupuesto VRAM del Jetson).
5. **Editor** (nemotron-3-nano) — corrige ortografía y gramática sin tocar el estilo GGM.
6. **Ensambla** el documento final en Markdown con frontmatter YAML, catálogo de escenas y ficha de personajes.
7. **Sube a Google Drive** y actualiza el estado en Google Sheets.
8. **Actualiza la memoria narrativa** (últimas 10 historias) para mantener continuidad del universo.

---

## 2. Arquitectura

```
┌─────────────────────────────────────────────────────┐
│                    app/main.py                       │
│              Typer CLI Entry Point                   │
│         serve | run | status | bible                 │
└────────────────────┬────────────────────────────────┘
                     │
         ┌───────────▼───────────┐
         │  APScheduler (cada 6h)│
         │  PipelineOrchestrator │
         └───────────┬───────────┘
                     │
    ┌────────────────┼────────────────────┐
    │                │                    │
    ▼                ▼                    ▼
BibleClient    StoryMemory         SheetsClient
(GetBible API) (story_memory.json) (Google Sheets)
                                         │
         ┌───────────────────────────────▼──────────┐
         │             OllamaPool                    │
         │  (1..N endpoints como agentes "vivos")    │
         │                                           │
         │  ┌──────────┐  ┌──────────┐              │
         │  │Strategist│  │Architect │              │
         │  │mistral-  │  │deepseek- │              │
         │  │nemo      │  │r1:8b     │              │
         │  └──────────┘  └──────────┘              │
         │  ┌──────────┐  ┌──────────┐              │
         │  │ Writer   │  │ Editor   │              │
         │  │gpt-oss:  │  │nemotron- │              │
         │  │20b       │  │3-nano    │              │
         │  └──────────┘  └──────────┘              │
         └────────────────────┬──────────────────────┘
                              │
              ┌───────────────▼──────────────────┐
              │         DriveClient               │
              │      (Google Drive upload)        │
              └───────────────┬──────────────────┘
                              │
              ┌───────────────▼──────────────────┐
              │    FastAPI Dashboard Server       │
              │    WebSocket broadcast hub        │
              │    Pokémon 8-bit pixel-art UI     │
              └──────────────────────────────────┘
```

**Principios de diseño:**

| Principio | Implementación |
|---|---|
| Separación de capas | `config` → `core` → `agents` → `integrations` → `dashboard` |
| Tipado estricto | Pydantic v2 en todos los modelos de datos |
| Sin estado global mutable | Cada clase administra su propio estado |
| Async todo | `httpx.AsyncClient`, `asyncio`, WebSocket nativo |
| Configuración externalizada | Un único `.env` → `settings.py` |
| Prompts centralizados | `config/prompts.py` — fuente única de verdad |
| Resiliencia | `async_retry` (tenacity) en todas las llamadas externas |

---

## 3. Estructura de directorios

```
app/
│
├── main.py                  # CLI entry point (Typer)
├── run.sh                   # Script de arranque (crea venv, instala deps)
├── requirements.txt         # Dependencias Python
│
├── config/
│   ├── settings.py          # BaseSettings — lee .env, expone propiedades
│   └── prompts.py           # System prompts y templates de usuario para cada agente
│
├── core/
│   ├── story.py             # Modelos Pydantic: Story, Blueprint, Capitulo, Escena,
│   │                        #   NarrativeStrategy, BiblePassage, QueueRow, StoryMemory
│   ├── bible.py             # BibleStateManager + BibleClient (GetBible API v2)
│   ├── memory.py            # StoryMemoryManager (story_memory.json, últimas 10)
│   └── pipeline.py          # PipelineOrchestrator — orquesta todo el flujo
│
├── agents/
│   ├── base.py              # BaseAgent ABC: _generate(), _extract_json()
│   ├── strategist.py        # StrategistAgent (TeólogoNarrativo)
│   ├── architect.py         # ArchitectAgent (ArquitectoBlueprint)
│   ├── writer.py            # WriterAgent (EscritorGGM, chunked)
│   └── editor.py            # EditorAgent (EditorEspañol)
│
├── integrations/
│   ├── ollama.py            # OllamaPool, OllamaAgent (multi-endpoint)
│   ├── sheets.py            # SheetsClient (lectura/escritura cola)
│   └── drive.py             # DriveClient (subida de historias)
│
├── dashboard/
│   ├── server.py            # FastAPI app + WebSocket hub
│   ├── templates/
│   │   └── index.html       # Dashboard HTML (Pokémon top-down map)
│   └── static/
│       ├── style.css        # Pixel-art CSS (sprites por box-shadow, CRT scanlines)
│       └── game.js          # Lógica del juego (WS, typewriter, canvas map)
│
└── utils/
    ├── logger.py            # Rich + file handler (log diario)
    └── retry.py             # async_retry decorator (tenacity)
```

---

## 4. Los agentes

Todos extienden `BaseAgent` y se instancian con el `OllamaPool`. En el Jetson
(single GPU) comparten el único endpoint; la arquitectura soporta N endpoints.

### Teólogo Narrativo — `StrategistAgent`
| Campo | Valor |
|---|---|
| Modelo | `mistral-nemo:latest` (~4GB VRAM) |
| Sprite | Mago azul con báculo-cruz |
| Entrada | Versículos bíblicos + contexto de memoria narrativa |
| Salida | `NarrativeStrategy` (moraleja, escenario, personajes, elementos mágicos, premisa GGM) |
| Temperatura | 0.8 — creativo pero coherente |
| Max tokens | 2048 |

### Arquitecto — `ArchitectAgent`
| Campo | Valor |
|---|---|
| Modelo | `deepseek-r1:8b` (~6GB VRAM) |
| Sprite | Personaje verde con planos |
| Entrada | `NarrativeStrategy` serializado |
| Salida | `Blueprint` (12 capítulos con escenas, prompts SD, diálogos TTS) |
| Temperatura | 0.7 |
| Max tokens | 8192 |

### Escritor — `WriterAgent`
| Campo | Valor |
|---|---|
| Modelo | `gpt-oss:20b` (~14GB VRAM) |
| Sprite | Personaje púrpura con pluma |
| Entrada | Blueprint en chunks de 3 capítulos |
| Salida | Prosa narrativa GGM (≥800 palabras/capítulo) |
| Temperatura | 0.85 — máxima creatividad |
| Max tokens | 6144 por chunk |

### Editor — `EditorAgent`
| Campo | Valor |
|---|---|
| Modelo | `nemotron-3-nano:latest` (~3GB VRAM) |
| Sprite | Personaje naranja con lápiz |
| Entrada | Historia cruda completa (o en partes de 6000 chars) |
| Salida | Historia corregida y pulida |
| Temperatura | 0.3 — conservador, preserva estilo |
| Max tokens | 8192 |

---

## 5. El pipeline

```
Trigger (cron 6h o manual)
│
├─[1] BibleClient.fetch_passage()
│      Lee bible_state.json → construye URL GetBible API
│      → BiblePassage (versículos tipados)
│
├─[2] StrategistAgent.analyze(passage, memory_context)
│      → NarrativeStrategy (JSON → Pydantic)
│
├─[3] SheetsClient.append_row()  [si configurado]
│      Agrega fila PENDING en Queue_Historias
│
├─[4] ArchitectAgent.build_blueprint(strategy)
│      → Blueprint (12 capítulos con metadata)
│
├─[5] SheetsClient.update_row_status(PROCESSING)
│
├─[6] WriterAgent.write_chunks(blueprint, strategy)
│      Loop en chunks de 3 capítulos
│      → Blueprint con cap.prosa poblada
│
├─[7] PipelineOrchestrator._assemble_story()
│      → raw Markdown con YAML frontmatter
│
├─[8] EditorAgent.edit(raw_story)
│      → historia editada (partes de 6000 chars si es larga)
│
├─[9] _save_story() → data/Historia_B-XXXXX.md
│
├─[10] DriveClient.upload_story(path)
│       → URL pública en Google Drive
│
├─[11] SheetsClient.update_row_status(COMPLETED)
│
├─[12] StoryMemoryManager.add(story)
│       Actualiza story_memory.json
│
└─[13] BibleStateManager.advance()
        Avanza verse_start, chapter, book_index
```

**Manejo de errores:**
- Cualquier excepción en el pipeline marca la fila Sheets como `FAILED` con el traceback en `Error_Log`.
- OOM en Ollama → la fila queda `FAILED_OOM` (detectado si el error contiene "out of memory").
- En el próximo ciclo, filas `PROCESSING` atascadas se resetean a `PENDING` automáticamente.

---

## 6. El dashboard

Accesible en `http://<IP>:8080` una vez arrancado con `serve`.

### Mapa del mundo (canvas)
Mapa top-down 30×20 tiles en paleta 8-bit (verde, agua, piedra, arena).
Los **4 agentes** son sprites pixel-art CSS posicionados sobre el mapa:

| Agente | Posición | Animación IDLE | Animación THINKING |
|---|---|---|---|
| Teólogo | Noroeste (altar) | `idle-bob` lento | Brillo pulsante azul |
| Arquitecto | Centro-norte | `idle-bob` | Brillo pulsante verde |
| Escritor | Centro-este | `idle-bob` | Brillo pulsante púrpura |
| Editor | Suroeste | `idle-bob` | Brillo pulsante naranja |

Clic en un sprite → dialog box con estado actual del agente (modelo, tarea, t/s).

### Dialog box (estilo Pokémon)
- Fondo `#c8d8e8`, borde doble oscuro, retrato del agente activo.
- Efecto typewriter (15ms/carácter).
- Cola de mensajes — se procesan secuencialmente, 4s de pausa entre cada uno.

### Party panel
Muestra los 4 agentes como si fueran el equipo Pokémon:
- **HP bar** verde→amarillo→rojo según estado (IDLE/LOADING/THINKING/DONE/ERROR)
- **Tokens/segundo** en tiempo real
- **Tarea actual** mientras trabaja

### Battle log
Stream de eventos en tiempo real vía WebSocket.
Colores por tipo: dorado (start), verde (done), rojo (error), azul (agent_done), etc.

### Controles
| Botón | Acción |
|---|---|
| `▶ NUEVA HISTORIA` | Lanza `POST /api/pipeline/run` |
| `■ DETENER` | Cancela la tarea asyncio en curso |
| `📚 VER HISTORIAS` | Carga últimas 15 historias del disco |
| `🧠 MEMORIA` | Muestra las últimas 10 entradas de `story_memory.json` |
| `🤖 AGENTES` | Verifica estado de Ollama y actualiza sprites |

**Teclado:**
- `Enter` → Nueva historia
- `Escape` → Cierra modal
- `R` → Refresca historias y estado

---

## 7. API REST

Todos los endpoints están documentados en `/api/docs` (Swagger UI).

| Método | Endpoint | Descripción |
|---|---|---|
| `GET` | `/` | Dashboard HTML |
| `GET` | `/api/status` | Estado completo: agentes, bible, sistema, last_run |
| `GET` | `/api/stories` | Lista de historias en disco (frontmatter parseado) |
| `GET` | `/api/events` | Últimos 50 eventos del pipeline |
| `GET` | `/api/agents` | Estado detallado de cada agente Ollama |
| `GET` | `/api/memory` | Entradas de story_memory.json |
| `GET` | `/api/ollama/models` | Modelos disponibles en cada endpoint Ollama |
| `POST` | `/api/pipeline/run` | Inicia un ciclo del pipeline |
| `POST` | `/api/pipeline/stop` | Cancela el pipeline en curso |
| `WS` | `/ws` | Stream de eventos en tiempo real |

### WebSocket — protocolo de mensajes

**Servidor → cliente:**
```json
{ "event": "pipeline_start",  "data": { "story_id": "B-..." },              "ts": 1234567890.0 }
{ "event": "phase",           "data": { "phase": "writer", "story_id": "…" }, "ts": … }
{ "event": "agent_done",      "data": { "agent": "strategist", "moraleja": "…" }, "ts": … }
{ "event": "agents_update",   "data": { "agents": [...], "system": {...} },  "ts": … }
{ "event": "pipeline_done",   "data": { "titulo": "…", "elapsed_s": 1420 }, "ts": … }
{ "event": "pipeline_error",  "data": { "error": "…" },                     "ts": … }
{ "event": "story_completed", "data": { "titulo": "…", "referencia": "…" }, "ts": … }
{ "event": "heartbeat",       "data": { "agents": [...], "system": {...} },  "ts": … }
```

**Cliente → servidor:**
```json
{ "action": "run_pipeline" }
```

---

## 8. Configuración

Todas las variables se leen del `.env` en la raíz del proyecto.
Ver `app/config/settings.py` para valores por defecto.

| Variable | Por defecto | Descripción |
|---|---|---|
| `OLLAMA_URLS` | `http://localhost:11434` | Endpoints Ollama separados por coma |
| `OLLAMA_TIMEOUT` | `600` | Timeout en segundos por llamada |
| `OLLAMA_KEEP_ALIVE` | `120` | Segundos que el modelo queda en VRAM tras usarse |
| `MODEL_STRATEGIST` | `mistral-nemo:latest` | Modelo del Teólogo |
| `MODEL_ARCHITECT` | `deepseek-r1:8b` | Modelo del Arquitecto |
| `MODEL_WRITER` | `gpt-oss:20b` | Modelo del Escritor |
| `MODEL_EDITOR` | `nemotron-3-nano:latest` | Modelo del Editor |
| `BIBLE_TRANSLATION` | `sse` | Traducción GetBible (Sagradas Escrituras 1569) |
| `BIBLE_VERSES_COUNT` | `10` | Versículos por ciclo |
| `GSHEETS_SPREADSHEET_ID` | `` | ID del Spreadsheet (vacío = desactivado) |
| `GOOGLE_CREDENTIALS_PATH` | `` | Ruta al `client_secret_*.json` |
| `GOOGLE_TOKEN_PATH` | `` | Ruta al `token.json` (auto-generado en OAuth) |
| `MAX_CHAPTERS` | `12` | Capítulos por historia |
| `WRITER_CHUNK_SIZE` | `3` | Capítulos por llamada al Escritor |
| `PIPELINE_INTERVAL_HOURS` | `6` | Frecuencia del cron interno |
| `DASHBOARD_HOST` | `0.0.0.0` | Host del servidor |
| `DASHBOARD_PORT` | `8080` | Puerto del servidor |

---

## 9. Inicio rápido

```bash
# Desde la raíz del proyecto
./app/run.sh serve

# Un ciclo manual
./app/run.sh run

# Ver estado
./app/run.sh status

# Posición bíblica actual
./app/run.sh bible
```

Ver `INSTALL.md` para instalación completa paso a paso.

---

## 10. Diferencias vs workflow n8n

| Aspecto | n8n workflow | Python app |
|---|---|---|
| Tipado | Ninguno — JS dinámico | Pydantic v2 estricto en todos los modelos |
| Testabilidad | Imposible sin n8n corriendo | Importable, mockeable, unit-testeable |
| Depuración | Logs dispersos en n8n UI | Rich + logs diarios en `logs/` |
| Modificar prompts | Editar JSON del workflow, re-importar | Editar `config/prompts.py`, restart |
| Añadir agente | Reestructurar nodos n8n | Crear clase en `agents/`, registrar en pipeline |
| Multi-Ollama | No soportado | `OLLAMA_URLS=url1,url2` en `.env` |
| Dashboard | FastAPI separado con metrics básicas | Dashboard integrado con sprites vivos y WS |
| Retry | `n8n-nodes-base.httpRequest` manual | `async_retry` automático en toda llamada externa |
| Dependencia n8n | Docker + n8n container obligatorio | Solo Python 3.10+ + Ollama |
