# INSTALL.md — Guía de instalación y operación

> INNOVALABS — Fábrica de Literatura Bíblica v4.0 — Python App
> Hardware de referencia: NVIDIA Jetson AGX Orin Developer Kit 64GB / aarch64

---

## Índice

1. [Requisitos previos](#1-requisitos-previos)
2. [Instalación](#2-instalación)
3. [Configuración del entorno (.env)](#3-configuración-del-entorno-env)
4. [Configuración de Google (Sheets + Drive)](#4-configuración-de-google-sheets--drive)
5. [Verificación del sistema](#5-verificación-del-sistema)
6. [Operación](#6-operación)
7. [Monitoreo](#7-monitoreo)
8. [Gestión de modelos Ollama](#8-gestión-de-modelos-ollama)
9. [Modificar la app](#9-modificar-la-app)
10. [Troubleshooting](#10-troubleshooting)
11. [Multi-instancia Ollama (avanzado)](#11-multi-instancia-ollama-avanzado)
12. [Actualizar y hacer backup](#12-actualizar-y-hacer-backup)

---

## 1. Requisitos previos

### Sistema operativo y hardware

```
OS:      Ubuntu 22.04.5 LTS (aarch64)
CPU:     ARMv8 (12 núcleos @ 2.2 GHz)
RAM:     64 GB unificada (CPU+GPU)
GPU:     Ampere (CUDA 12.6, JetPack 6.2.2)
```

### Software base

| Componente | Versión mínima | Verificar |
|---|---|---|
| Python | 3.10 | `python3 --version` |
| pip | 23.0 | `pip3 --version` |
| Ollama | 0.3+ | `ollama --version` |
| curl | cualquiera | `curl --version` |
| Docker (opcional) | 24+ | `docker --version` |

**Instalar Python 3.10+ si no está presente:**
```bash
sudo apt update && sudo apt install -y python3.10 python3.10-venv python3-pip
```

**Instalar Ollama (si no está instalado):**
```bash
curl -fsSL https://ollama.com/install.sh | sh
# Para Jetson (aarch64), Ollama detecta automáticamente la GPU NVIDIA L4T
sudo systemctl enable ollama
sudo systemctl start ollama
```

---

## 2. Instalación

### 2.1 Clonar / posicionarse en el proyecto

```bash
cd /home/sergiok/PycharmProjects/n8n-writer-workflow-v1
```

### 2.2 Crear entorno virtual e instalar dependencias

El script `run.sh` hace esto automáticamente, pero también puedes hacerlo manualmente:

```bash
# Crear venv (Python 3.10+)
python3 -m venv .venv
source .venv/bin/activate

# Instalar dependencias
pip install --upgrade pip
pip install -r app/requirements.txt
```

> **Nota Jetson:** Todas las dependencias de `requirements.txt` tienen wheels `aarch64`
> disponibles en PyPI. No se requiere compilar desde fuente.

### 2.3 Verificar instalación

```bash
source .venv/bin/activate
python -c "import fastapi, httpx, pydantic, tenacity, rich; print('OK')"
```

---

## 3. Configuración del entorno (.env)

El archivo `.env` vive en la **raíz del proyecto** (no dentro de `app/`).
`setup.sh` lo genera con valores por defecto. Edítalo antes de arrancar la app:

```bash
nano .env
```

### Variables esenciales

```dotenv
# ── Ollama ────────────────────────────────────────────────────────
# URL(s) de Ollama. Para múltiples instancias: url1,url2,url3
OLLAMA_URLS=http://localhost:11434

# Segundos sin uso antes de descargar el modelo de VRAM (0 = no descargar)
OLLAMA_KEEP_ALIVE=120

# Timeout por llamada LLM en segundos (el escritor puede tardar ~20 min)
OLLAMA_TIMEOUT=1200

# ── Modelos ───────────────────────────────────────────────────────
MODEL_STRATEGIST=mistral-nemo:latest
MODEL_ARCHITECT=deepseek-r1:8b
MODEL_WRITER=gpt-oss:20b
MODEL_EDITOR=nemotron-3-nano:latest

# ── Biblia ────────────────────────────────────────────────────────
BIBLE_TRANSLATION=sse
BIBLE_VERSES_COUNT=10

# ── Google (dejar vacío para deshabilitar) ────────────────────────
GSHEETS_SPREADSHEET_ID=1CR3IqdGMy6EShPSBIGq3l6uHt2SWnRTCgYq0x9am0Wk
GOOGLE_CREDENTIALS_PATH=./client_secret_712047557259-xxxx.apps.googleusercontent.com.json
GOOGLE_TOKEN_PATH=./data/token.json

# ── Pipeline ──────────────────────────────────────────────────────
MAX_CHAPTERS=12
WRITER_CHUNK_SIZE=3
PIPELINE_INTERVAL_HOURS=6

# ── Dashboard ─────────────────────────────────────────────────────
DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=8080
```

### Variables opcionales / avanzadas

```dotenv
# Desactivar scheduler automático (solo usar modo manual)
# Útil en desarrollo para no disparar ciclos inesperados
PIPELINE_INTERVAL_HOURS=999999

# Cambiar el número de versículos por ciclo
BIBLE_VERSES_COUNT=15

# Cambiar el tamaño de chunk del escritor (reduce si hay OOM)
WRITER_CHUNK_SIZE=2
```

---

## 4. Configuración de Google (Sheets + Drive)

> Si no necesitas sincronización con Google, deja `GSHEETS_SPREADSHEET_ID` vacío.
> El pipeline seguirá funcionando y guardará historias localmente en `data/`.

### 4.1 Crear proyecto en Google Cloud Console

1. Ve a [console.cloud.google.com](https://console.cloud.google.com)
2. Crea un nuevo proyecto o usa el existente (`INNOVALABS`).
3. Habilita las APIs:
   - `Google Sheets API`
   - `Google Drive API`
4. Ve a **Credenciales → Crear credenciales → ID de cliente OAuth 2.0**
5. Tipo de aplicación: **Aplicación de escritorio**
6. Descarga el JSON y guárdalo en la raíz del proyecto.
7. Actualiza `GOOGLE_CREDENTIALS_PATH` en `.env` con el nombre del archivo.

### 4.2 Primera autenticación OAuth

La primera vez que la app intente conectarse a Google, abrirá una ventana de
navegador para autorizar el acceso. En el Jetson sin pantalla:

```bash
# Opción A: Ejecutar en la terminal con DISPLAY (si tienes entorno gráfico)
source .venv/bin/activate
python -c "from app.integrations.sheets import SheetsClient; SheetsClient().get_all_rows()"

# Opción B: Autenticar desde tu laptop y copiar el token.json al Jetson
# En tu laptop (mismo directorio, mismas credenciales):
python -c "from app.integrations.sheets import SheetsClient; SheetsClient().get_all_rows()"
# Autoriza en el navegador → se genera token.json
# Copia token.json al Jetson: data/token.json
scp ./data/token.json sergiok@<JETSON_IP>:/home/sergiok/PycharmProjects/n8n-writer-workflow-v1/data/token.json
```

### 4.3 Estructura del Google Sheet

La hoja `Queue_Historias` debe tener exactamente estas columnas en orden:

| A | B | C | D | E | F | G | H | I |
|---|---|---|---|---|---|---|---|---|
| ID | Fecha | Tema | Contexto | Estado | Path_Archivo | Moraleja | Blueprint_JSON | Error_Log |

Para crear la hoja desde cero:
1. Abre el spreadsheet.
2. Renombra la primera hoja a `Queue_Historias`.
3. Agrega los encabezados en la fila 1 (exactamente como están arriba).

---

## 5. Verificación del sistema

### 5.1 Verificar Ollama y modelos

```bash
# Estado del servicio
systemctl status ollama

# Modelos disponibles
curl -s http://localhost:11434/api/tags | python3 -m json.tool

# Test de generación (debe completar en <30s)
curl -s http://localhost:11434/api/generate \
  -d '{"model":"mistral-nemo:latest","prompt":"Hola, responde en español","stream":false}' \
  | python3 -m json.tool
```

### 5.2 Verificar GetBible API

```bash
# Debe devolver JSON con versículos de Proverbios 1:1-10
curl -s "https://query.getbible.net/v2/sse/Proverbs+1:1-10" | python3 -m json.tool
```

### 5.3 Verificar la app Python

```bash
source .venv/bin/activate

# Estado del sistema
python -m app.main status

# Posición bíblica
python -m app.main bible
```

### 5.4 Verificar VRAM antes de correr

```bash
# Memoria disponible en el Jetson (unified memory)
free -h

# Uso actual de GPU
cat /sys/kernel/debug/nvmap/iovmm/maps 2>/dev/null | head -20
# o
nvidia-smi 2>/dev/null || tegrastats --interval 1000 &
```

**Presupuesto VRAM por fase:**

| Fase | Modelo | VRAM |
|---|---|---|
| Teólogo | mistral-nemo | ~4 GB |
| Arquitecto | deepseek-r1:8b | ~6 GB |
| Escritor | gpt-oss:20b | ~14 GB |
| Editor | nemotron-3-nano | ~3 GB |

Con `OLLAMA_KEEP_ALIVE=120`, cada modelo se descarga 2 minutos después de usarse.
El escritor (~14 GB) es el cuello de botella — asegúrate de tener al menos 16 GB libres.

---

## 6. Operación

### 6.1 Arranque completo (dashboard + scheduler)

```bash
cd /home/sergiok/PycharmProjects/n8n-writer-workflow-v1

# Usando el script (recomendado)
./app/run.sh serve

# O directamente
source .venv/bin/activate
python -m app.main serve --port 8080
```

El dashboard queda accesible en `http://<IP_JETSON>:8080`.

### 6.2 Correr un ciclo manual

```bash
./app/run.sh run
# o
source .venv/bin/activate
python -m app.main run
```

### 6.3 Opciones del CLI

```
python -m app.main --help

  serve    Inicia el servidor dashboard + scheduler automático
  run      Ejecuta un ciclo del pipeline ahora
  status   Muestra estado actual (biblia, modelos, historias)
  bible    Muestra la posición actual en la Biblia

python -m app.main serve --help
  --host TEXT     Host del servidor     [default: 0.0.0.0]
  --port INTEGER  Puerto del servidor   [default: 8080]
  --reload        Modo hot-reload (dev) [default: False]
  --no-schedule   Desactiva el cron     [default: activo]
```

### 6.4 Ejecutar como servicio systemd

Crea `/etc/systemd/system/innovalabs.service`:

```ini
[Unit]
Description=INNOVALABS Fábrica de Literatura Bíblica
After=network.target ollama.service
Requires=ollama.service

[Service]
Type=simple
User=sergiok
WorkingDirectory=/home/sergiok/PycharmProjects/n8n-writer-workflow-v1
ExecStart=/home/sergiok/PycharmProjects/n8n-writer-workflow-v1/.venv/bin/python \
          -m app.main serve --port 8080
Restart=on-failure
RestartSec=30
StandardOutput=append:/home/sergiok/PycharmProjects/n8n-writer-workflow-v1/logs/service.log
StandardError=append:/home/sergiok/PycharmProjects/n8n-writer-workflow-v1/logs/service.log
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable innovalabs
sudo systemctl start innovalabs
sudo systemctl status innovalabs
```

### 6.5 Ver logs en tiempo real

```bash
# Log del día de hoy
tail -f logs/ejecucion_$(date +%Y-%m-%d).log

# Log del servicio systemd
sudo journalctl -u innovalabs -f

# Solo eventos de error
grep "ERROR\|FAILED" logs/ejecucion_$(date +%Y-%m-%d).log
```

### 6.6 Pausar/reanudar el scheduler sin reiniciar

Desde el dashboard: botón `■ DETENER` cancela el ciclo activo.

Desde la API:
```bash
# Detener ciclo activo
curl -X POST http://localhost:8080/api/pipeline/stop

# Iniciar ciclo manual
curl -X POST http://localhost:8080/api/pipeline/run
```

---

## 7. Monitoreo

### 7.1 Dashboard web

`http://<IP>:8080` — actualización automática vía WebSocket cada 3s.

Secciones clave:
- **Mapa del mundo** — sprites de agentes con estado en tiempo real
- **Dialog box** — mensajes del sistema al estilo Pokémon
- **Party panel** — HP/velocidad de cada agente
- **Battle log** — stream de eventos del pipeline
- **Panel de historias** — últimas 15 generadas

### 7.2 API de estado

```bash
# Estado completo en JSON
curl -s http://localhost:8080/api/status | python3 -m json.tool

# Últimas 50 historias
curl -s http://localhost:8080/api/stories | python3 -m json.tool

# Estado de agentes Ollama
curl -s http://localhost:8080/api/agents | python3 -m json.tool

# Modelos disponibles en Ollama
curl -s http://localhost:8080/api/ollama/models | python3 -m json.tool
```

### 7.3 Archivos de estado

```bash
# Posición actual en la Biblia
cat data/bible_state.json

# Últimas 10 historias en memoria narrativa
cat data/story_memory.json | python3 -m json.tool

# Listar historias generadas (ordenadas por fecha)
ls -lt data/Historia_*.md

# Ver una historia
cat data/Historia_B-XXXXXXXXXX.md | head -50
```

### 7.4 Métricas de rendimiento (Jetson)

```bash
# CPU, RAM, GPU en tiempo real (cada 2 segundos)
tegrastats --interval 2000

# Solo memoria
free -h && cat /proc/meminfo | grep -E "MemTotal|MemFree|MemAvailable"
```

---

## 8. Gestión de modelos Ollama

### 8.1 Descargar los modelos necesarios

```bash
# Orden recomendado (de menor a mayor VRAM)
ollama pull nemotron-3-nano:latest  # ~3 GB — Editor
ollama pull mistral-nemo:latest     # ~4 GB — Teólogo
ollama pull deepseek-r1:8b          # ~6 GB — Arquitecto
ollama pull gpt-oss:20b             # ~14 GB — Escritor (el más lento)

# Verificar que están disponibles
ollama list
```

### 8.2 Cambiar un modelo

Edita `.env`:
```dotenv
MODEL_WRITER=qwen2.5:32b  # Por ejemplo, si tienes otro modelo grande
```
Reinicia la app. No se requiere cambiar código.

### 8.3 Forzar descarga de modelo de VRAM

```bash
# Ver qué modelo está cargado
curl -s http://localhost:11434/api/ps | python3 -m json.tool

# Descargar modelo (send keep_alive=0)
curl -s http://localhost:11434/api/generate \
  -d '{"model":"gpt-oss:20b","keep_alive":0}' > /dev/null
```

### 8.4 Ajuste de VRAM para el Jetson

Si el escritor (`gpt-oss:20b`) causa OOM:

```dotenv
# Opción 1: Reducir capítulos por chunk
WRITER_CHUNK_SIZE=2

# Opción 2: Descargar el modelo entre chunks (más lento pero seguro)
OLLAMA_KEEP_ALIVE=0

# Opción 3: Reducir el total de capítulos
MAX_CHAPTERS=8
```

---

## 9. Modificar la app

### 9.1 Cambiar los prompts (sin tocar lógica)

Todos los prompts están en `app/config/prompts.py`. Ejemplo — cambiar el estilo del Teólogo:

```python
# app/config/prompts.py
STRATEGIST_SYSTEM = """\
Eres el Teólogo Narrativo del universo literario INNOVALABS.
Tu misión: transformar versículos bíblicos en premisas narrativas
al estilo de Isabel Allende — realismo mágico chileno...
"""
```

Reinicia la app para que los cambios surtan efecto. Los prompts se cargan en el inicio.

### 9.2 Añadir un nuevo agente

**Paso 1:** Crear `app/agents/my_agent.py`:
```python
from app.agents.base import BaseAgent
from app.integrations.ollama import OllamaPool
from app.config.settings import settings

class MyAgent(BaseAgent):
    agent_id = "ollama-0"
    display_name = "Mi Agente"
    model = settings.model_strategist  # o cualquier modelo
    sprite_id = "my_agent"
    color_hex = "#ff0000"

    async def process(self, data: str) -> str:
        return await self._generate(
            system="Eres un agente especializado en...",
            prompt=data,
            task_label="Procesando...",
        )
```

**Paso 2:** Registrar en `app/core/pipeline.py`:
```python
from app.agents.my_agent import MyAgent

class PipelineOrchestrator:
    def __init__(self):
        ...
        self.my_agent = MyAgent(self.pool)

    async def run_once(self):
        ...
        result = await self.my_agent.process(some_input)
```

**Paso 3:** Añadir el sprite en el dashboard:

En `app/dashboard/templates/index.html`, dentro de `#agents-overlay`:
```html
<div class="agent-sprite" id="sprite-my_agent" data-agent="my_agent">
  <div class="sprite-body my-agent-sprite"></div>
  <div class="sprite-name pixel-text">Mi Agente</div>
  ...
</div>
```

En `app/dashboard/static/style.css`, añadir posición y sprite CSS.

### 9.3 Cambiar el orden de la Biblia

En `app/core/bible.py`, edita la lista `BIBLE_BOOKS`:
```python
BIBLE_BOOKS = [
    ("Genesis", 50),    # Empieza por Génesis
    ("Exodus", 40),
    ...
]
```

Luego resetea `data/bible_state.json`:
```bash
echo '{"book_index": 0, "chapter": 1, "verse_start": 1, "total_generated": 0}' \
  > data/bible_state.json
```

### 9.4 Añadir un endpoint al dashboard

En `app/dashboard/server.py`:
```python
@app.get("/api/my_endpoint")
async def my_endpoint():
    # Tu lógica aquí
    return JSONResponse({"data": "..."})
```

En `app/dashboard/static/game.js`:
```javascript
async function myFeature() {
    const res = await fetch("/api/my_endpoint");
    const data = await res.json();
    showDialog("MI FEATURE", JSON.stringify(data), "🔮");
}
```

Añadir botón en el HTML:
```html
<button class="menu-btn pixel-text" onclick="myFeature()">🔮 MI FEATURE</button>
```

### 9.5 Modificar el modelo de datos

Los modelos Pydantic están en `app/core/story.py`. Si Ollama devuelve nuevos campos:

```python
class NarrativeStrategy(BaseModel):
    moraleja: str
    escenario: Escenario
    ...
    nuevo_campo: Optional[str] = None  # Añadir campo opcional con default
```

Si el campo es **obligatorio**, actualiza también el prompt en `config/prompts.py`
para que el modelo siempre lo incluya.

### 9.6 Modo desarrollo (hot-reload)

```bash
source .venv/bin/activate
python -m app.main serve --reload --no-schedule
```

Con `--reload`, uvicorn recarga la app en cada cambio de archivo Python.
`--no-schedule` evita que el cron dispare ciclos mientras desarrollas.

---

## 10. Troubleshooting

### Error: `ModuleNotFoundError: No module named 'app'`

```bash
# Asegúrate de estar en la raíz del proyecto, no dentro de app/
cd /home/sergiok/PycharmProjects/n8n-writer-workflow-v1
source .venv/bin/activate
python -m app.main status
```

### Error: `Connection refused` en Ollama

```bash
# Verificar que Ollama corre
systemctl status ollama

# Reiniciar Ollama
sudo systemctl restart ollama

# Esperar a que esté listo y verificar
sleep 5 && curl http://localhost:11434/api/tags
```

### Pipeline falla con OOM (Out of Memory)

Señales: el proceso muere durante la fase de escritura, fila queda en `FAILED_OOM`.

```bash
# 1. Verificar uso de memoria
free -h

# 2. Liberar el modelo de VRAM si quedó cargado
curl -s http://localhost:11434/api/generate \
  -d '{"model":"gpt-oss:20b","keep_alive":0}' > /dev/null

# 3. Reducir chunks en .env
echo "WRITER_CHUNK_SIZE=2" >> .env

# 4. Reiniciar la app
./app/run.sh serve
```

### Google Sheets: `FileNotFoundError: credentials not found`

```bash
# Verificar que el archivo existe
ls -la client_secret_*.json

# Verificar que GOOGLE_CREDENTIALS_PATH en .env apunta al archivo correcto
grep GOOGLE_CREDENTIALS_PATH .env
```

### Google Sheets: `Token has been expired or revoked`

```bash
# Borrar el token y re-autenticar
rm -f data/token.json
python -m app.main run  # Abrirá el flujo OAuth de nuevo
```

### Dashboard no carga (WebSocket desconectado)

```bash
# Verificar que el servidor responde
curl http://localhost:8080/api/status

# Ver logs de error
tail -50 logs/ejecucion_$(date +%Y-%m-%d).log | grep ERROR

# Verificar el puerto
ss -tlnp | grep 8080
```

### El escritor tarda demasiado (>30 min por chunk)

El escritor `gpt-oss:20b` puede tardar 15-25 minutos por chunk de 3 capítulos
en el Jetson. Esto es normal. Para acelerar:

```bash
# Reducir la longitud máxima de respuesta en .env
# (editar app/agents/writer.py directamente)
# max_tokens=6144 → max_tokens=3072 en _generate()

# O reducir capítulos por historia
MAX_CHAPTERS=6
```

### Historias con JSON inválido del LLM

Si el Arquitecto o Teólogo devuelven JSON malformado con frecuencia:

1. Verifica que el modelo está correctamente descargado: `ollama list`
2. Sube la temperatura 0.05 en `app/agents/architect.py`
3. O cambia a un modelo con mejor adherencia a JSON (ej: `deepseek-r1:14b`)

---

## 11. Multi-instancia Ollama (avanzado)

El `OllamaPool` soporta múltiples endpoints. Útil si tienes varios dispositivos
Jetson en red, o si montas varias instancias en puertos distintos.

### Configuración

```dotenv
# .env
OLLAMA_URLS=http://localhost:11434,http://192.168.1.101:11434,http://192.168.1.102:11434
```

### Cómo funciona

En la implementación actual, todos los agentes usan `agent_id = "ollama-0"` (el
primero del pool). Para asignar agentes a instancias específicas, edita los agentes:

```python
# app/agents/writer.py — usar el segundo endpoint para el escritor (el más pesado)
class WriterAgent(BaseAgent):
    agent_id = "ollama-1"   # <— cambiar aquí
```

```python
# app/agents/strategist.py — primer endpoint para los más pequeños
class StrategistAgent(BaseAgent):
    agent_id = "ollama-0"
```

Esto permite distribuir la carga de VRAM entre varios dispositivos.

### Verificar estado de todos los endpoints

```bash
curl -s http://localhost:8080/api/ollama/models | python3 -m json.tool
```

---

## 12. Actualizar y hacer backup

### Backup de datos críticos

```bash
# Script de backup (ejecutar periódicamente)
BACKUP_DIR="/backup/innovalabs/$(date +%Y-%m-%d)"
mkdir -p "$BACKUP_DIR"

cp data/bible_state.json "$BACKUP_DIR/"
cp data/story_memory.json "$BACKUP_DIR/"
cp -r data/Historia_*.md "$BACKUP_DIR/" 2>/dev/null || true
cp .env "$BACKUP_DIR/env.backup"
echo "Backup en $BACKUP_DIR"
```

### Resetear posición bíblica

```bash
# Resetear a Proverbios 1:1
cat > data/bible_state.json << 'EOF'
{
  "book_index": 0,
  "chapter": 1,
  "verse_start": 1,
  "total_generated": 0
}
EOF
```

### Resetear memoria narrativa

```bash
cat > data/story_memory.json << 'EOF'
{
  "recent_stories": [],
  "max_entries": 10
}
EOF
```

### Actualizar dependencias Python

```bash
source .venv/bin/activate
pip install --upgrade -r app/requirements.txt
```

### Actualizar Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl restart ollama
```

---

## Apéndice A — Estructura de archivos de salida

Cada historia se guarda en `data/Historia_B-XXXXXXXXXX.md` con esta estructura:

```markdown
---
id: Título de la obra
referencia: Proverbs 1:21-30
traduccion: sse
moraleja: La moraleja universal...
escenario: Ciudad latinoamericana, siglo XIX
tono: épico melancólico
tema: La redención
compatible_comic: true
compatible_tts: true
compatible_sd: true
---

# Título de la obra
### Subtítulo poético

> *Premisa GGM...*

## Capítulo 1: Título poético

[Prosa narrativa GGM — ≥800 palabras]

...

---
## Catálogo de Escenas (Comic / Storyboard)

### Escena 1 — Cap. 1
- **Lugar:** ...
- **Prompt SD:** `...`

---
## Ficha de Personajes

```json
[...]
```
```

## Apéndice B — Diagrama de flujo de datos entre módulos

```
.env
 └──► settings.py ──────────────────────────┐
                                             │
bible_state.json ──► BibleStateManager       │
                          │                  │
story_memory.json ──► StoryMemoryManager     │
                          │                  ▼
GetBible API ────────► BibleClient     PipelineOrchestrator
                          │                  │
                          └──────────────────┤
                                             │
                               ┌─────────────▼──────────────┐
                               │         OllamaPool          │
                               │  ┌──────────────────────┐  │
                               │  │ OllamaAgent (x N)    │  │
                               │  │  url, state, stats   │  │
                               │  └──────────────────────┘  │
                               └──────────┬─────────────────┘
                                          │
                          ┌───────────────┼───────────────┐
                          ▼               ▼               ▼
                    Strategist       Architect         Writer
                    NarrativeStrategy Blueprint     prosa chapitres
                          │               │               │
                          └───────────────┴───────────────┘
                                          │
                                      Editor
                                    (historia editada)
                                          │
                              ┌───────────┴───────────┐
                              ▼                       ▼
                        data/Historia_*.md      DriveClient
                        (disco local)       (Google Drive)
                              │
                         SheetsClient
                       (Queue_Historias)
                              │
                        WebSocket Hub
                    (FastAPI /ws endpoint)
                              │
                       Dashboard UI
                    (Pokémon 8-bit map)
```
