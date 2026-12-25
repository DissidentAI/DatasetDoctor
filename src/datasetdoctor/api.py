"""HTTP API and static front end."""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

from . import __version__
from .audit import AuditError
from .card import render_card
from .export_md import to_markdown
from .hub import HubClient
from .i18n import GROUP_TITLES, STATUS, localize, pick_lang
from .ids import DatasetRef, InvalidDatasetRef, parse_dataset_ref
from .service import DEGRADED_S, FRESH_S, AuditService, Busy

EXAMPLES = (
    "DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA",
    "scikit-learn/adult-census-income",
    "stanfordnlp/imdb",
)
_REPO_WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
WEB_DIR = Path(os.environ.get("DD_WEB_DIR") or _REPO_WEB)

_CSP = "; ".join((
    "default-src 'self'", "img-src 'self' data: blob:", "style-src 'self' 'unsafe-inline'",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'",
    # Hugging Face shows Spaces inside a frame.
    "frame-ancestors 'self' https://huggingface.co https://*.huggingface.co",
))


def create_app(service: AuditService | None = None, *, web_dir: Path = WEB_DIR, warm: bool | None = None) -> FastAPI:
    warm = os.environ.get("DD_WARM") == "1" if warm is None else warm

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.service = service or AuditService(HubClient())
        task = asyncio.create_task(_warm(app.state.service)) if warm else None
        yield
        if task:
            task.cancel()
        await app.state.service.client.aclose()

    app = FastAPI(title="DatasetDoctor", version=__version__, lifespan=lifespan, docs_url="/api/docs",
                  redoc_url=None, openapi_url="/api/openapi.json")

    # Starlette leaves text/event-stream alone, so live progress is not buffered.
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = _CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(InvalidDatasetRef)
    async def invalid(_: Request, error: InvalidDatasetRef) -> JSONResponse:
        return JSONResponse({"error": error.code}, 422)

    @app.exception_handler(AuditError)
    async def failed(_: Request, error: AuditError) -> JSONResponse:
        return JSONResponse({"error": error.code}, error.http)

    @app.exception_handler(Busy)
    async def busy(_: Request, __: Busy) -> JSONResponse:
        return JSONResponse({"error": "busy"}, 429, headers={"Retry-After": "60"})

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/examples")
    async def examples(request: Request) -> list[dict[str, Any]]:
        """Example datasets. Figures appear only once a real audit has produced them."""
        return [_example(request.app.state.service, name) for name in EXAMPLES]

    @app.get("/api/audit")
    async def audit(request: Request, dataset: str, config: str | None = None, split: str | None = None,
                    lang: str = "en", refresh: bool = False) -> dict[str, Any]:
        ref = parse_dataset_ref(dataset, config, split)
        report = await request.app.state.service.audit(ref, client_id=_client(request), refresh=refresh)
        return _present(report, lang)

    @app.get("/api/audit/stream")
    async def stream(request: Request, dataset: str, config: str | None = None, split: str | None = None,
                     lang: str = "en", refresh: bool = False) -> StreamingResponse:
        ref = parse_dataset_ref(dataset, config, split)
        events = _events(request.app.state.service, ref, _client(request), refresh, lang)
        return StreamingResponse(events, media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    async def _report(request: Request, dataset: str, config: str | None, split: str | None, lang: str) -> dict[str, Any]:
        ref = parse_dataset_ref(dataset, config, split)
        return localize(await request.app.state.service.audit(ref, client_id=_client(request)), lang)

    @app.get("/api/report.json")
    async def report_json(request: Request, dataset: str, config: str | None = None, split: str | None = None, lang: str = "en"):
        report = await _report(request, dataset, config, split, lang)
        return _download(json.dumps(report, indent=2, ensure_ascii=False), "application/json", report, "json")

    @app.get("/api/report.md")
    async def report_md(request: Request, dataset: str, config: str | None = None, split: str | None = None, lang: str = "en"):
        report = await _report(request, dataset, config, split, lang)
        return _download(to_markdown(report), "text/markdown; charset=utf-8", report, "md")

    @app.get("/api/card.png")
    async def card(request: Request, dataset: str, config: str | None = None, split: str | None = None,
                   lang: str = "en", download: bool = False):
        report = await _report(request, dataset, config, split, lang)
        data = await asyncio.to_thread(render_card, report)
        if download:
            return _download(data, "image/png", report, "png")
        return Response(data, media_type="image/png", headers={"Cache-Control": "public, max-age=600"})

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def index(request: Request) -> Response:
        page = web_dir / "index.html"
        if not page.is_file():
            return HTMLResponse("<p>The web interface is not built. Run <code>npm run build</code> in web/.</p>", 503)
        return HTMLResponse(page.read_text("utf-8").replace("<!--dd:meta-->", _meta(request)))

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def static(path: str) -> Response:
        root = web_dir.resolve()
        file = (root / path).resolve()
        if path.startswith("api/") or not file.is_relative_to(root) or not file.is_file() or file.name == "index.html":
            return JSONResponse({"error": "not_found"}, 404)
        long_lived = path.startswith("assets/")
        return FileResponse(file, headers={"Cache-Control": f"public, max-age={31536000 if long_lived else 3600}"})

    return app


async def _warm(service: AuditService) -> None:
    """Keep the examples of the landing page ready, gently: one dataset at a time."""
    while True:
        complete = True
        for name in EXAMPLES:
            try:
                report = await service.audit(parse_dataset_ref(name), client_id="warm-up")
                complete = complete and not report["degraded"]
            except (AuditError, Busy):
                complete = False
            await asyncio.sleep(3)
        await asyncio.sleep(FRESH_S if complete else 2 * DEGRADED_S)


def _example(service: AuditService, name: str) -> dict[str, Any]:
    try:
        report = service.cached(parse_dataset_ref(name))
    except AuditError:
        report = None
    if report is None:
        return {"id": name, "summary": None}
    return {"id": name, "summary": {
        "size": report["size"], "coverage": report["coverage"], "tally": report["tally"], "license": report["dataset"]["license"],
    }}


def _present(report: dict[str, Any], lang: str) -> dict[str, Any]:
    lang = pick_lang(lang)
    return {**localize(report, lang), "labels": {"groups": GROUP_TITLES[lang], "status": STATUS[lang]}}


def _client(request: Request) -> str:
    """Used only for in-memory rate limiting. Never logged or stored."""
    if os.environ.get("DD_TRUST_PROXY") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()[:64]
    return request.client.host if request.client else "unknown"


def _download(content: str | bytes, media_type: str, report: dict[str, Any], extension: str) -> Response:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", report["dataset"]["id"])
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="datasetdoctor_{stem}.{extension}"'})


async def _events(service: AuditService, ref: DatasetRef, client_id: str, refresh: bool, lang: str) -> AsyncIterator[str]:
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def work() -> None:
        try:
            report = await service.audit(ref, client_id=client_id, refresh=refresh, emit=queue.put)
            await queue.put({"type": "report", "report": _present(report, lang)})
        except AuditError as error:
            await queue.put({"type": "error", "error": error.code})
        except Busy:
            await queue.put({"type": "error", "error": "busy"})
        except Exception:
            await queue.put({"type": "error", "error": "internal"})
            raise
        finally:
            await queue.put(None)

    task = asyncio.create_task(work())
    try:
        while (event := await queue.get()) is not None:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    finally:
        # A closed tab stops the audit instead of spending requests for nobody.
        if not task.done():
            task.cancel()


def _public_base(request: Request) -> str:
    if url := os.environ.get("DD_PUBLIC_URL"):
        return url.rstrip("/")
    if host := os.environ.get("SPACE_HOST"):  # set by Hugging Face Spaces
        return f"https://{host}"
    return str(request.base_url).rstrip("/")


def _meta(request: Request) -> str:
    """Link previews. Shared reports show their own card."""
    base = _public_base(request)
    title, description = "DatasetDoctor", "Check your dataset before you train. Audit any public Hugging Face dataset from its URL."
    image, page = f"{base}/og.png", f"{base}/"
    if dataset := request.query_params.get("dataset"):
        try:
            ref = parse_dataset_ref(dataset, request.query_params.get("config"), request.query_params.get("split"))
        except InvalidDatasetRef:
            ref = None
        if ref:
            query = {"dataset": ref.id, "config": ref.config, "split": ref.split,
                     "lang": pick_lang(request.query_params.get("lang"))}
            query = urlencode({k: v for k, v in query.items() if v})
            title, image, page = f"{ref.id}, checked by DatasetDoctor", f"{base}/api/card.png?{query}", f"{base}/?{query}"
    tags = {"og:type": "website", "og:site_name": "DatasetDoctor", "og:title": title, "og:description": description,
            "og:url": page, "og:image": image, "og:image:width": "2400", "og:image:height": "1260"}
    lines = [f'<meta property="{k}" content="{html.escape(v, quote=True)}">' for k, v in tags.items()]
    lines += ['<meta name="twitter:card" content="summary_large_image">',
              f'<meta name="twitter:title" content="{html.escape(title, quote=True)}">',
              f'<meta name="twitter:image" content="{html.escape(image, quote=True)}">']
    return "\n    ".join(lines)


app = create_app()
