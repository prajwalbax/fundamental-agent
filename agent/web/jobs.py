"""Background report jobs for the web front end.

A report takes minutes (fetch, sixteen narrated sections, PDF), so a request returns a job ID
at once and the page polls it. Jobs run one at a time on a single worker thread: yfinance,
SEC EDGAR and a local fallback model all prefer one caller, and a second request simply
queues. Each job calls `orchestrator.run()` unchanged; the job only records which stage is
running and where the outputs landed. Jobs live in memory and are lost on restart, but every
run's manifest and reports are on disk as usual.
"""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

# Stage names from orchestrator.run(), in order, with the label the page shows.
STAGES = [
    ("ingest", "Fetching filings & market data"),
    ("analyze", "Computing metrics, flags & valuation"),
    ("resolve_models", "Checking the narration model"),
    ("narrate", "Writing & fact-checking every section"),
    ("render", "Rendering the report"),
    ("render_pdf", "Exporting the PDF"),
]
MAX_JOBS_KEPT = 50


@dataclass
class Job:
    id: str
    ticker: str
    name: str = ""
    status: str = "queued"  # queued | running | ok | held | failed
    stage: Optional[str] = None
    stages_done: list[str] = field(default_factory=list)
    created: float = field(default_factory=time.time)
    started: Optional[float] = None
    finished: Optional[float] = None
    reason: str = ""
    run_id: str = ""
    outputs: dict[str, str] = field(default_factory=dict)  # kind -> file name in reports/
    key: tuple = field(default=(), repr=False)  # (ticker, options): what makes two requests the same
    sections_done: int = 0  # narration progress, within the "narrate" stage
    sections_total: int = 0
    model: str = ""  # the narration model that wrote the report
    model_fallback: bool = False  # True when it isn't the primary (e.g. the primary's quota ran out)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("key", None)
        now = self.finished or time.time()
        d["elapsed_s"] = round(now - self.started, 1) if self.started else 0.0
        return d


class JobManager:
    def __init__(self, runner: Optional[Callable] = None):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="report")
        self._runner = runner  # injected in tests; defaults to orchestrator.run

    def submit(self, ticker: str, name: str = "", **options) -> Job:
        """Queue a report, or hand back the one already queued or running for the same
        ticker and options, so a second request for the same
        company (another tab, a refreshed page) never waits for a duplicate run."""
        key = (ticker, tuple(sorted(options.items())))
        with self._lock:
            for existing in self._jobs.values():
                if existing.status in ("queued", "running") and existing.key == key:
                    return existing
            job = Job(id=uuid.uuid4().hex[:12], ticker=ticker, name=name, key=key)
            self._jobs[job.id] = job
            self._trim()
        self._pool.submit(self._execute, job, options)
        return job

    def get_id_for(self, ticker: str, **options) -> Optional[str]:
        """ID of the queued or running job a request with these options would join, if any."""
        key = (ticker, tuple(sorted(options.items())))
        with self._lock:
            return next((j.id for j in self._jobs.values()
                         if j.status in ("queued", "running") and j.key == key), None)

    def get(self, job_id: str) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            d = job.to_dict()
            if job.status == "queued":
                d["queue_position"] = sum(1 for j in self._jobs.values()
                                          if j.status in ("queued", "running") and j.created < job.created)
            return d

    def _trim(self) -> None:
        done = sorted((j for j in self._jobs.values() if j.finished), key=lambda j: j.finished)
        for j in done[: max(0, len(self._jobs) - MAX_JOBS_KEPT)]:
            self._jobs.pop(j.id, None)

    def _on_stage(self, job: Job, name: str) -> None:
        with self._lock:
            if job.stage and job.stage not in job.stages_done:
                job.stages_done.append(job.stage)
            job.stage = name

    def _on_section(self, job: Job, done: int, total: int) -> None:
        with self._lock:
            # A switch to a fallback model rewrites the report, so the count starts again.
            job.sections_done, job.sections_total = done, total

    def _execute(self, job: Job, options: dict) -> None:
        from agent.orchestrator import RunOptions

        with self._lock:
            job.status, job.started = "running", time.time()
        try:
            runner = self._runner
            if runner is None:
                from agent.orchestrator import run as runner
            result = runner(RunOptions(ticker=job.ticker, on_stage=lambda s: self._on_stage(job, s),
                                       on_section=lambda d, t: self._on_section(job, d, t), **options))
            m = result.manifest
            with self._lock:
                if job.stage and job.stage not in job.stages_done and m.status != "failed":
                    job.stages_done.append(job.stage)
                job.status, job.reason, job.run_id = m.status, m.status_reason or "", m.run_id
                pins = getattr(m, "models", None) or []
                job.model = pins[0].tag if pins else ""
                job.model_fallback = bool(getattr(m, "model_fallback_used", False))
                if m.status == "ok":
                    job.outputs = {k: p.name for k, p in result.outputs.items() if k in ("html", "pdf", "md")}
        except Exception as e:  # run() records its own failures; this is a crash outside it
            with self._lock:
                job.status, job.reason = "failed", f"{type(e).__name__}: {e}"
        finally:
            with self._lock:
                job.finished = time.time()
