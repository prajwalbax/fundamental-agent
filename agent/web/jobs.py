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

    def to_dict(self) -> dict:
        d = asdict(self)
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
        job = Job(id=uuid.uuid4().hex[:12], ticker=ticker, name=name)
        with self._lock:
            self._jobs[job.id] = job
            self._trim()
        self._pool.submit(self._execute, job, options)
        return job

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

    def _execute(self, job: Job, options: dict) -> None:
        from agent.orchestrator import RunOptions

        with self._lock:
            job.status, job.started = "running", time.time()
        try:
            runner = self._runner
            if runner is None:
                from agent.orchestrator import run as runner
            result = runner(RunOptions(ticker=job.ticker, on_stage=lambda s: self._on_stage(job, s), **options))
            m = result.manifest
            with self._lock:
                if job.stage and job.stage not in job.stages_done and m.status != "failed":
                    job.stages_done.append(job.stage)
                job.status, job.reason, job.run_id = m.status, m.status_reason or "", m.run_id
                if m.status == "ok":
                    job.outputs = {k: p.name for k, p in result.outputs.items() if k in ("html", "pdf", "md")}
        except Exception as e:  # run() records its own failures; this is a crash outside it
            with self._lock:
                job.status, job.reason = "failed", f"{type(e).__name__}: {e}"
        finally:
            with self._lock:
                job.finished = time.time()
