"""The web front end: one search page over the same pipeline the CLI runs.

    python -m agent serve            # http://127.0.0.1:8000

Routes:
    GET  /                      the search page (static/index.html)
    POST /api/resolve           {"query": "..."} -> the company and ticker (resolver.py)
    POST /api/reports           {"ticker": "TSLA"} -> a job ID; the report runs in the background
    GET  /api/reports/{job_id}  the job's stage, status and output files
    GET  /api/tape              live last price and day change for the ticker strip
    GET  /reports/{file}        a finished report (HTML, PDF or MD) from REPORTS_DIR

The server binds to localhost by default. It has no authentication, so don't expose it.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent.config import settings
from agent.report.builder import BRAND, WATERMARK
from agent.report.themes import THEMES
from agent.web import resolver
from agent.web.jobs import STAGES, JobManager

STATIC = Path(__file__).parent / "static"
TAPE_SYMBOLS = ["^GSPC", "^IXIC", "^DJI", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
                "JPM", "KO", "BRK-B", "V"]
TAPE_LABELS = {"^GSPC": "S&P 500", "^IXIC": "NASDAQ", "^DJI": "DOW"}
TAPE_TTL_S = 300


class ResolveIn(BaseModel):
    query: str = Field(min_length=1, max_length=resolver.MAX_QUERY_CHARS)


class ReportIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=12)
    name: str = Field(default="", max_length=120)
    theme: Optional[str] = None
    refresh: bool = False


def _fetch_tape() -> list[dict]:
    """Last close and change on the prior close, from one batched yfinance download."""
    import yfinance as yf

    data = yf.download(TAPE_SYMBOLS, period="5d", interval="1d", progress=False,
                       auto_adjust=False, threads=True)
    closes = data["Close"]
    out = []
    for sym in TAPE_SYMBOLS:
        if sym not in closes:
            continue
        series = closes[sym].dropna()
        if len(series) < 2:
            continue
        last, prev = float(series.iloc[-1]), float(series.iloc[-2])
        out.append({"symbol": TAPE_LABELS.get(sym, sym), "price": round(last, 2),
                    "change_pct": round((last / prev - 1) * 100, 2) if prev else None})
    return out


def create_app(jobs: Optional[JobManager] = None, reports_dir: Optional[Path] = None,
               tape_fetcher=_fetch_tape, resolve_fn=resolver.resolve) -> FastAPI:
    app = FastAPI(title=BRAND, docs_url=None, redoc_url=None)
    jobs = jobs or JobManager()
    reports_root = Path(reports_dir or settings.reports_dir).resolve()
    tape_cache: dict = {"at": 0.0, "items": []}
    tape_lock = threading.Lock()

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/meta")
    def meta():
        return {"brand": BRAND, "disclaimer": WATERMARK, "resolver_model": settings.resolver_model,
                "stages": [{"id": s, "label": label} for s, label in STAGES],
                "themes": sorted(THEMES), "default_theme": settings.report_theme}

    # Plain `def` routes run in FastAPI's thread pool, so the blocking network calls inside
    # them never stall the event loop.
    @app.post("/api/resolve")
    def resolve(body: ResolveIn):
        try:
            return resolve_fn(body.query).to_dict()
        except resolver.ResolveError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.post("/api/reports", status_code=202)
    def start_report(body: ReportIn):
        ticker = body.ticker.strip().upper()
        if not resolver.is_valid_ticker(ticker):
            raise HTTPException(status_code=422, detail=f"'{body.ticker}' is not a valid ticker")
        if body.theme is not None and body.theme not in THEMES:
            raise HTTPException(status_code=422, detail=f"unknown theme '{body.theme}'")
        before = jobs.get_id_for(ticker, theme=body.theme, refresh=body.refresh)
        job = jobs.submit(ticker, body.name, theme=body.theme, refresh=body.refresh)
        out = jobs.get(job.id)
        out["joined"] = before == job.id  # this request joined a report already in progress
        return out

    @app.get("/api/reports/{job_id}")
    def report_status(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="no such job (the server may have restarted)")
        return job

    @app.get("/api/tape")
    def tape():
        with tape_lock:
            if time.time() - tape_cache["at"] > TAPE_TTL_S:
                try:
                    items = tape_fetcher()
                except Exception:
                    items = []
                # A failed fetch is retried after a minute, not served as stale prices.
                tape_cache.update(items=items, at=time.time() if items else time.time() - TAPE_TTL_S + 60)
            return {"items": tape_cache["items"], "as_of": tape_cache["at"]}

    @app.get("/reports/{name}", include_in_schema=False)
    def report_file(name: str, download: bool = False):
        path = (reports_root / name).resolve()
        if path.parent != reports_root or path.suffix not in (".html", ".pdf", ".md") or not path.is_file():
            raise HTTPException(status_code=404, detail="report not found")
        return FileResponse(path, filename=name if download else None)

    @app.middleware("http")
    async def revalidate_static(request, call_next):
        # The page's files change between releases; make the browser re-check them on every
        # load (a cheap 304 when unchanged) so a stale stylesheet never meets a new script.
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def serve(host: Optional[str] = None, port: Optional[int] = None) -> None:
    import uvicorn

    uvicorn.run(create_app(), host=host or settings.web_host, port=port or settings.web_port,
                log_level="warning")
