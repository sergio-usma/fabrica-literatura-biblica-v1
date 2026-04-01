"""FastAPI dashboard server — pixel-art Pokemon 8-bit interface."""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Set

import psutil
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from app.config.settings import settings
from app.core.pipeline import PipelineOrchestrator
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)

# ── App setup ────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).parent

app = FastAPI(
    title="INNOVALABS — Fábrica de Literatura Bíblica",
    version="4.0.0",
    docs_url="/api/docs",
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

static_dir = BASE_DIR / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ── Globals ───────────────────────────────────────────────────────────────────

orchestrator = PipelineOrchestrator()
_ws_clients: Set[WebSocket] = set()
_event_log: List[Dict[str, Any]] = []
_pipeline_task: asyncio.Task | None = None


# ── WebSocket broadcast ───────────────────────────────────────────────────────

async def broadcast(event: str, data: Dict[str, Any]) -> None:
    msg = json.dumps({"event": event, "data": data, "ts": time.time()})
    dead = set()
    for ws in _ws_clients.copy():
        try:
            await ws.send_text(msg)
        except Exception:
            dead.add(ws)
    _ws_clients -= dead
    _event_log.append({"event": event, "data": data, "ts": time.time()})
    if len(_event_log) > 200:
        _event_log.pop(0)


def sync_emit(event: str, data: Dict[str, Any]) -> None:
    """Called from pipeline (sync context) — schedules broadcast."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(broadcast(event, data))
    except Exception:
        pass


# Register pipeline event hook
orchestrator.on_event(sync_emit)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/status")
async def api_status():
    stories = list(settings.historias_dir.glob("Historia_*.md"))
    return JSONResponse({
        "pipeline_running": orchestrator.is_running,
        "agents": orchestrator.agents_status(),
        "bible_state": orchestrator.bible.state_manager.current.model_dump(),
        "story_count": len(stories),
        "memory_entries": len(orchestrator.memory.recent),
        "last_run": orchestrator._last_run_stats,
        "system": _system_metrics(),
    })


@app.get("/api/stories")
async def api_stories():
    historias_dir = settings.historias_dir
    stories = sorted(
        historias_dir.glob("Historia_*.md"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    result = []
    for p in stories[:20]:
        # Read frontmatter only (first 20 lines)
        lines = p.read_text(encoding="utf-8").splitlines()[:30]
        fm = {}
        in_fm = False
        for line in lines:
            if line.strip() == "---":
                in_fm = not in_fm
                continue
            if in_fm and ":" in line:
                k, _, v = line.partition(":")
                fm[k.strip()] = v.strip()
        result.append({
            "filename": p.name,
            "size_kb": round(p.stat().st_size / 1024, 1),
            "mtime": p.stat().st_mtime,
            **fm,
        })
    return JSONResponse(result)


@app.get("/api/events")
async def api_events():
    return JSONResponse(_event_log[-50:])


@app.post("/api/pipeline/run")
async def api_run_pipeline():
    global _pipeline_task
    if orchestrator.is_running:
        return JSONResponse({"ok": False, "error": "Pipeline already running"}, status_code=409)
    _pipeline_task = asyncio.create_task(_run_pipeline())
    await broadcast("pipeline_start", {"triggered_by": "dashboard"})
    return JSONResponse({"ok": True, "message": "Pipeline started"})


@app.post("/api/pipeline/stop")
async def api_stop_pipeline():
    global _pipeline_task
    if _pipeline_task and not _pipeline_task.done():
        _pipeline_task.cancel()
        return JSONResponse({"ok": True, "message": "Pipeline cancelled"})
    return JSONResponse({"ok": False, "error": "No running pipeline"})


@app.get("/api/agents")
async def api_agents():
    await orchestrator.pool.check_health()
    return JSONResponse(orchestrator.agents_status())


@app.get("/api/memory")
async def api_memory():
    entries = [e.model_dump() for e in orchestrator.memory.recent]
    return JSONResponse(entries)


@app.get("/api/ollama/models")
async def api_ollama_models():
    import httpx
    results = []
    for agent in orchestrator.pool.agents:
        try:
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{agent.url}/api/tags")
                models = r.json().get("models", []) if r.status_code == 200 else []
                results.append({"url": agent.url, "models": models})
        except Exception as e:
            results.append({"url": agent.url, "error": str(e)})
    return JSONResponse(results)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _ws_clients.add(ws)
    log.info(f"WS client connected ({len(_ws_clients)} total)")
    try:
        # Send initial state
        await ws.send_text(json.dumps({
            "event": "init",
            "data": {
                "agents": orchestrator.agents_status(),
                "pipeline_running": orchestrator.is_running,
                "event_log": _event_log[-20:],
            },
            "ts": time.time(),
        }))
        # Keep alive + forward messages
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=15.0)
                data = json.loads(msg)
                await _handle_ws_message(ws, data)
            except asyncio.TimeoutError:
                # Send heartbeat
                await ws.send_text(json.dumps({
                    "event": "heartbeat",
                    "data": {
                        "agents": orchestrator.agents_status(),
                        "system": _system_metrics(),
                        "pipeline_running": orchestrator.is_running,
                    },
                    "ts": time.time(),
                }))
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(ws)
        log.info(f"WS client disconnected ({len(_ws_clients)} remaining)")


async def _handle_ws_message(ws: WebSocket, data: Dict[str, Any]) -> None:
    action = data.get("action")
    if action == "run_pipeline":
        asyncio.create_task(_run_pipeline())
        await ws.send_text(json.dumps({"event": "ack", "data": {"action": action}}))


async def _run_pipeline():
    story = await orchestrator.run_once()
    if story:
        await broadcast("story_completed", {
            "id": story.id,
            "titulo": story.titulo,
            "referencia": story.referencia,
            "moraleja": story.moraleja,
        })


# ── Background status broadcaster ─────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    log.info("INNOVALABS Dashboard starting…")
    asyncio.create_task(_status_broadcaster())
    await orchestrator.pool.check_health()


async def _status_broadcaster():
    """Broadcasts agent status every 3 seconds to all WS clients."""
    while True:
        await asyncio.sleep(3)
        if _ws_clients:
            await broadcast("agents_update", {
                "agents": orchestrator.agents_status(),
                "system": _system_metrics(),
                "pipeline_running": orchestrator.is_running,
            })


def _system_metrics() -> Dict[str, Any]:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=None)
    disk = psutil.disk_usage(str(settings.base_dir))
    return {
        "ram_used_gb": round(vm.used / 1024**3, 1),
        "ram_total_gb": round(vm.total / 1024**3, 1),
        "ram_percent": vm.percent,
        "cpu_percent": cpu,
        "disk_free_gb": round(disk.free / 1024**3, 1),
    }
