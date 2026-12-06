"""
API Gateway — routes incoming HTTP and WebSocket requests to the appropriate
downstream microservice and serves the static SPA files.

The routing table itself lives in routes.py as declarative data (see that
module's docstring for why) — this file just resolves a matched service
name to its actual URL and proxies the request.
"""
import os
import asyncio
from typing import Optional
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
import httpx
import websockets

from services.gateway.routes import resolve_service
from shared.spa import is_page_path, standalone_page
from services.common.logging_config import configure_json_logging
from services.common.request_id import RequestIDMiddleware, current_request_id, REQUEST_ID_HEADER

AUTH_URL     = os.getenv("AUTH_URL",     "http://auth:8001")
PROJECTS_URL = os.getenv("PROJECTS_URL", "http://projects:8002")
RUNS_URL     = os.getenv("RUNS_URL",     "http://runs:8003")
AI_URL       = os.getenv("AI_URL",       "http://ai:8004")

logger = configure_json_logging("gateway")

app = FastAPI(title="API Gateway", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.add_middleware(RequestIDMiddleware, logger=logger)

_http = httpx.AsyncClient(timeout=30)


def _upstream(path: str) -> Optional[str]:
    """Resolve which service URL owns `path`, via the declarative routing
    table in routes.py. Returns None for a path that matches no known
    route — the caller responds 404 rather than guessing a service."""
    service = resolve_service(path)
    if service is None:
        return None
    return {"auth": AUTH_URL, "projects": PROJECTS_URL, "runs": RUNS_URL, "ai": AI_URL}[service]


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy(path: str, request: Request):
    full_path = f"/api/{path}"
    base = _upstream(full_path)
    if base is None:
        return JSONResponse({"detail": "Not found"}, status_code=404)
    url = f"{base}{full_path}"
    if request.query_params:
        url = f"{url}?{request.query_params}"

    body = await request.body()
    headers = {k: v for k, v in request.headers.items()
               if k.lower() not in ("host", "content-length")}
    # Override rather than rely on whatever the client sent: RequestIDMiddleware
    # may have just minted this id (client didn't send one), and the downstream
    # service must see the exact id gateway's own request log used.
    headers[REQUEST_ID_HEADER] = current_request_id()

    try:
        upstream_resp = await _http.request(
            method=request.method,
            url=url,
            content=body,
            headers=headers,
        )
        return Response(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
            headers=dict(upstream_resp.headers),
            media_type=upstream_resp.headers.get("content-type"),
        )
    except httpx.ConnectError:
        return JSONResponse({"detail": f"Service unavailable: {base}"}, status_code=503)
    except Exception as e:
        logger.error(f"Gateway error {request.method} {full_path}: {e}")
        return JSONResponse({"detail": "Gateway error"}, status_code=502)


# ─── WebSocket bridge ─────────────────────────────────────────────────────────

@app.websocket("/ws/runs/{run_id}")
async def ws_bridge(run_id: int, client_ws: WebSocket):
    await client_ws.accept()
    runs_ws_url = RUNS_URL.replace("http://", "ws://").replace("https://", "wss://")
    upstream_url = f"{runs_ws_url}/ws/runs/{run_id}"
    # Forward `?token=...` — services/runs authenticates the socket itself.
    if client_ws.url.query:
        upstream_url += f"?{client_ws.url.query}"
    close_code = 1000
    try:
        async with websockets.connect(upstream_url) as upstream_ws:
            async def client_to_upstream():
                try:
                    while True:
                        data = await client_ws.receive_text()
                        await upstream_ws.send(data)
                except (WebSocketDisconnect, Exception):
                    pass

            async def upstream_to_client():
                try:
                    async for msg in upstream_ws:
                        await client_ws.send_text(msg)
                except Exception:
                    pass

            # Whichever side ends first ends the bridge — waiting on both
            # would leave client_to_upstream blocked on the client's next
            # frame after the upstream had already closed.
            pumps = [asyncio.ensure_future(client_to_upstream()),
                     asyncio.ensure_future(upstream_to_client())]
            _, pending = await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            # Relay the upstream's application close code (4401/4404, see
            # shared/ws_protocol.py) instead of masking it as a normal close.
            upstream_code = getattr(upstream_ws, "close_code", None)
            if isinstance(upstream_code, int) and 4000 <= upstream_code <= 4999:
                close_code = upstream_code
    except Exception as e:
        logger.warning(f"WS bridge error run={run_id}: {e}")
    finally:
        try:
            await client_ws.close(code=close_code)
        except Exception:
            pass


# ─── Static SPA ───────────────────────────────────────────────────────────────

static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def root():
        return FileResponse(os.path.join(static_dir, "index.html"))

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("work/"):
            page = standalone_page(static_dir, full_path)
            return FileResponse(page) if page else Response(status_code=404, content="Not Found")
        # A missing API route, file or platform path is a real 404 (shared/spa.py).
        if not is_page_path(full_path):
            if full_path.startswith("api"):
                return JSONResponse(status_code=404, content={"detail": "Not Found"})
            return Response(status_code=404, content="Not Found")
        return FileResponse(os.path.join(static_dir, "index.html"))
