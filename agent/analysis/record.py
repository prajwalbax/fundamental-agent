"""Analysis stage: snapshot.v1 in, analysis.v1 out. No LLM, no network, no clock.

Runs the existing metrics/flags/valuation builders unchanged, then indexes every number
they produced into `figures` with a formula ID (agent/analysis/formulas.py) and the
snapshot fields it came from. The same snapshot always gives the same record hash.
"""
from __future__ import annotations

import re
from typing import Any

from agent.analysis import formulas
from agent.analysis.assessment import build_assessment
from agent.analysis.fair_value import build_fair_value, build_scenarios
from agent.analysis.flags import build_flags
from agent.analysis.metrics import build_metrics
from agent.analysis.valuation import build_valuation
from agent.contracts.hashing import canonical_hash
from agent.contracts.record import AnalysisRecordV1, Figure, FigureInputs, ProfileFacts, SourceText
from agent.contracts.snapshot import SnapshotV1
from agent.data.schemas import CompanyData
from agent.data.segments import normalize_label

# Same pattern as agent/llm/guard.py: a hyphen after a letter or digit is a range, not a minus.
_NUMBER_RE = re.compile(r"(?:(?<![\w])-)?\d[\d,]*\.?\d*")


class UnregisteredFigureError(Exception):
    pass


def data_sources_label(data: CompanyData) -> str:
    return "Yahoo Finance via yfinance" + (" and the company's latest 10-K on SEC EDGAR" if data.filing else "")


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _item_label(item: Any, index: int) -> str:
    if isinstance(item, dict):
        for k in ("label", "name"):
            if isinstance(item.get(k), str):
                return item[k]
    return str(index)


class _Indexer:
    def __init__(self, snapshot_sha256: str, strict: bool):
        self.snapshot_sha256 = snapshot_sha256
        self.strict = strict
        self.figures: list[Figure] = []
        self.unregistered: list[str] = []

    def _emit(self, fig_id: str, value: float, keys: list[str]):
        spec = formulas.lookup(keys)
        if spec is None:
            self.unregistered.append(f"{fig_id} (keys: {'.'.join(keys)})")
            return
        self.figures.append(Figure(
            id=fig_id, value=float(value), unit=spec.unit, formula_id=spec.formula_id,
            inputs=FigureInputs(snapshot_sha256=self.snapshot_sha256, fields=list(spec.inputs)),
        ))

    def _text(self, fig_id: str, text: str, keys: list[str]):
        for i, m in enumerate(_NUMBER_RE.finditer(text)):
            try:
                n = float(m.group().replace(",", ""))
            except ValueError:
                continue
            if 1900 <= n <= 2100 and float(n).is_integer():
                continue  # a year, not a figure
            spec = formulas.lookup(keys) or formulas.REGISTRY["text"]
            self.figures.append(Figure(
                id=f"{fig_id}#{i}", value=n, unit="as_stated", formula_id=formulas.REGISTRY["text"].formula_id,
                inputs=FigureInputs(snapshot_sha256=self.snapshot_sha256, fields=list(spec.inputs)),
            ))

    def walk(self, obj: Any, path: list[str], keys: list[str], labels: list[str] | None = None):
        if isinstance(obj, bool) or obj is None:
            return
        if _is_number(obj):
            self._emit(".".join(path), obj, keys)
            return
        if isinstance(obj, str):
            self._text(".".join(path), obj, keys)
            return
        if isinstance(obj, dict):
            in_map = bool(keys) and keys[-1] in formulas.MAP_KEYS
            for k, v in obj.items():
                if not in_map and k in formulas.SKIP_KEYS:
                    continue
                self.walk(v, path + [str(k)], keys if in_map else keys + [str(k)])
            return
        if isinstance(obj, (list, tuple)):
            for i, item in enumerate(obj):
                label = labels[i] if labels and i < len(labels) else _item_label(item, i)
                self.walk(item, path + [label], keys)


def build_record(snapshot: SnapshotV1, strict: bool = True) -> AnalysisRecordV1:
    data = snapshot.payload
    metrics = build_metrics(data)
    metrics["corporate_actions"] = {"splits": dict(data.splits), "dividends_per_share": dict(data.dividends_per_share)}
    flags = build_flags(data, metrics)
    valuation = build_valuation(data)
    valuation["fair_value"] = build_fair_value(data, metrics, flags, valuation)
    valuation["scenarios"] = build_scenarios(data, metrics, valuation)
    segments = data.segments.model_dump(mode="json") if data.segments else None
    if segments:  # older snapshots store names from before a display fix
        for item in segments.get("lines", []) + segments.get("gross_split", []):
            item["name"] = normalize_label(item["name"])
    assessment = build_assessment(metrics, valuation, segments)
    p = data.profile
    profile = ProfileFacts(
        ticker=p.ticker, name=p.name, sector=p.sector, industry=p.industry,
        market_cap=p.market_cap, shares_outstanding=p.shares_outstanding, current_price=p.current_price,
    )

    idx = _Indexer(snapshot.sha256, strict)
    idx.walk(profile.model_dump(mode="json"), ["profile"], ["profile"])
    labels = metrics.get("labels") or []
    for key, value in metrics.items():
        if key in formulas.SKIP_KEYS:
            continue
        # Per-year series are indexed by fiscal-year label, not position.
        is_series = (
            isinstance(value, list) and len(value) == len(labels)
            and all(v is None or _is_number(v) for v in value)
        )
        if is_series:
            for label, v in zip(labels, value):
                idx.walk(v, ["metrics", key, label], ["metrics", key])
        else:
            idx.walk(value, ["metrics", key], ["metrics", key])
    for i, flag in enumerate(flags):
        idx.walk(flag, ["flags", str(i)], ["flags"])
    idx.walk(valuation, ["valuation"], ["valuation"])
    if segments:
        idx.walk(segments, ["segments"], ["segments"])
    idx.walk(assessment, ["assessment"], ["assessment"])

    if strict and idx.unregistered:
        raise UnregisteredFigureError(
            "figures with no formula in agent/analysis/formulas.py: " + "; ".join(idx.unregistered[:10])
        )

    record = AnalysisRecordV1(
        snapshot_sha256=snapshot.sha256,
        profile=profile,
        source_text=SourceText(business_summary=p.summary, sha256=snapshot.summary_sha256),
        metrics=metrics,
        flags=flags,
        valuation=valuation,
        segments=segments,
        assessment=assessment,
        data_sources=data_sources_label(data),
        figures=idx.figures,
    )
    record.sha256 = record_hash(record)
    return record


def record_hash(record: AnalysisRecordV1) -> str:
    return canonical_hash(record.model_dump(mode="json", exclude={"sha256"}))
