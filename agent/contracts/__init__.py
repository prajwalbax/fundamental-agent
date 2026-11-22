"""Versioned contracts between pipeline stages (design doc: "Data model and contracts").

Three schemas define the system: snapshot.v1 (raw fetched data), analysis.v1 (every
computed figure, with its formula and inputs) and manifest.v1 (one run, end to end).
A change to a required field is a major version bump; `python -m agent schemas`
re-exports the JSON Schema files under schemas/ and tests/test_contracts.py fails
if they drift from the models.
"""
from __future__ import annotations

import json
from pathlib import Path

from agent.contracts.manifest import ManifestV1
from agent.contracts.record import AnalysisRecordV1
from agent.contracts.snapshot import SnapshotV1

SCHEMAS = {
    "snapshot.v1": SnapshotV1,
    "analysis.v1": AnalysisRecordV1,
    "manifest.v1": ManifestV1,
}

SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"


def schema_json(model) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


def export_schemas(out_dir: Path = SCHEMAS_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in SCHEMAS.items():
        path = out_dir / f"{name}.json"
        path.write_text(schema_json(model), encoding="utf-8")
        written.append(path)
    return written
