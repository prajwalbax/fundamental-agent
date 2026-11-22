# Fundamental Analysis Agent: Enterprise System Design

Nov 22, 2026 · @veb

This design turns the prototype pipeline (Yahoo Finance data, a deterministic analysis module, a local Qwen3 model for narration, and MD, PDF and HTML rendering) into an internal service with defined contracts, grounding controls, auditability and a clear path to production.

## Context and goals

The agent produces a structured fundamental-analysis report for a listed equity from public data, and an analyst reviews and uses it. It does not issue buy or sell recommendations and does not execute trades.

- Goal 1: a complete report (Markdown, PDF, HTML) for one ticker in under 3 minutes on the reference workstation
- Goal 2: every figure in the narrative traces to a computed value in the analysis record
- Goal 3: any report can be regenerated later from its stored inputs and versions
- Out of scope: real-time or intraday data, portfolio construction, personalized advice, order routing

## Requirements

Targets are proposed starting values. Each one gets confirmed or changed in the Phase 1 exit review.

| Attribute | Target | Notes |
| --- | --- | --- |
| End-to-end latency, one ticker | under 3 min | excludes first-time model download |
| Cost per report | under INR 2 on owned hardware | local model, so marginal cost is power and compute |
| Numeric grounding | 100% of figures traced | enforced by validator, not by prompt alone |
| Availability | 99% weekday business hours | batch-oriented, not a live service |
| Data freshness | stated as-of timestamp on every report | source fetch time recorded |
| Concurrency | 4 reports in parallel | bounded by GPU or CPU memory |
| Reproducibility | identical inputs and versions give identical numbers | narrative may vary, validator still passes |

## Architecture

&#91;embedded content: Architecture: components, data flow and control points\]

Data moves one way: Yahoo Finance feeds snapshots, snapshots feed the analysis record, and the record feeds narration. The grounding check compares every figure in the narrative against the record before any renderer runs, so a failed check stops the report rather than shipping an unsupported number. Every stage writes to the run manifest.

## Components

| Component | Responsibility | Technology | Interface |
| --- | --- | --- | --- |
| Ingestion | Fetch statements, prices and key stats; apply cache TTL; mark gaps | Python, yfinance | Writes snapshot to store |
| Snapshot store | Immutable, versioned raw data per ticker and fetch date | Object storage or local disk, JSON | Read by analysis; content-hashed |
| Analysis module | Compute ratios, growth, valuation and flags; no LLM calls | Python, pandas, numpy | Reads snapshot; writes analysis record |
| Analysis record | Single structured source of truth for all figures | JSON, JSON Schema | Read by narration, validator and renderer |
| Narration | Write section prose from the record only | Qwen3 via Ollama, pinned model tag | Returns Markdown with a figure list |
| Grounding check | Confirm every figure in prose matches the record; reject on mismatch | Python regex and tolerance rules | Blocks rendering on failure |
| Renderer | Build MD, HTML and PDF from one Markdown source | Jinja2 template, WeasyPrint or Playwright | Writes three files to output store |
| Orchestrator | Run stages in order, retry, record the run manifest | Python job runner, later a queue | Triggered by CLI or API |

## Data model and contracts

Three schemas define the system. Each carries a `schema_version` field, and a change to a required field is a major version bump.

1. **Snapshot** (`snapshot.v1`): ticker, fetch timestamp, source, statement line items as `null` when missing, and a SHA-256 of the payload.
2. **Analysis record** (`analysis.v1`): each metric with its value, unit, formula ID, inputs (snapshot hash and field names), and flags such as negative free cash flow.
3. **Report manifest** (`manifest.v1`): snapshot hash, analysis hash, model tag and digest, prompt template version, validator result, renderer version, and output file hashes.

Rule: the narration stage receives only the analysis record. It never receives raw snapshot data, so the numbers it can cite are bounded.

## Deployment

Phase 1 runs on one analyst workstation with a local GPU and the Ollama runtime. Phase 3 moves the same containers onto a small internal cluster.

- **Phase 1 (single node):** Python package, Ollama as a local service, outputs on local disk. Model weights pinned by digest.
- **Phase 2 (team server):** Containerized services behind an internal API, shared snapshot store on object storage, Ollama on a GPU host. Jobs queue through a worker pool.
- **Phase 3 (enterprise):** Kubernetes or equivalent, per-tenant namespaces, secrets from a managed vault, multiple model replicas for throughput.

The yfinance dependency is the largest external risk, so ingestion can be swapped for a licensed market-data feed without touching the analysis or narration stages.

## Security, compliance and data governance

- **Data classification:** market data is public, but the analyst's watchlists, notes and any internal valuation assumptions are confidential. Those stay inside the tenant boundary.
- **Licensing:** yfinance scrapes unofficial endpoints. Commercial use needs a licensed feed or counsel sign-off. This is tracked as a release gate.
- **Model security:** weights come from a mirrored, checksum-verified registry. No model runs from an unpinned tag.
- **Prompt injection:** source text from web pages is never passed to the model. Only numeric fields and fixed labels from the analysis record are.
- **Access control:** role-based access to reports. Analysts see their own runs; reviewers see a queue; admins manage model and template versions.
- **Audit:** every run writes a manifest. Reports are immutable once rendered, and corrections create a new version.
- **Retention:** raw snapshots kept 400 days, reports per the firm's record policy. Deletion requests are handled by the data owner.

## Observability, quality and operations

**Metrics per run:** stage durations, snapshot age, figures checked, figures failed, tokens per second, peak memory, and retries.

**Quality gates:**

1. Grounding check passes with zero unmatched figures.
2. Golden-set regression: 20 reference tickers with approved outputs. Any change to a figure is a failure; narrative drift is reviewed by a human.
3. Schema validation on all three contracts.

**Alerts:** ingestion failure rate above 10% in a day, validator failure rate above 5%, model latency above twice the baseline.

**Runbooks:** Yahoo data outage (fall back to cached snapshot and label the report as stale), model host down (queue jobs, do not fall back to a different model silently), validator failure (hold report, route to reviewer).

## Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| yfinance breaks or is rate-limited | High | High | Cache snapshots; add licensed feed adapter; label stale data |
| Licensing restricts commercial use | Medium | High | Release gate; licensed feed in Phase 2 |
| Model invents a figure | Medium | High | Grounding check blocks render; figures only from record |
| Qwen3 narrative quality is weak | Medium | Medium | Golden-set review; try larger quantization if hardware allows |
| Analysts over-trust the output | Medium | High | Watermark, as-of date, methodology appendix, no buy or sell wording |
| Corporate actions distort history | Medium | Medium | Use adjusted prices; flag splits and dividends in record |

## Roadmap

Each phase ends with a review. The next phase starts only when its exit criteria pass.

- [ ] **Phase 1, MVP (30 days):** ingestion, analysis record, Qwen3 narration, grounding check, three renderers. Exit: golden set passes; one analyst completes five reports end to end.
- [ ] **Phase 2, team server (60 days):** API, job queue, shared store, licensed data adapter, role-based access. Exit: licensing cleared; 20 reports per day sustained for a week.
- [ ] **Phase 3, enterprise (90 days):** multi-tenant deployment, SSO, audit export, model registry, monitoring dashboards. Exit: security review passed; availability target met for one full month.

These durations assume one engineer for Phase 1 and a small team from Phase 2. They are planning estimates, not commitments.

## Open questions

- [ ] **Data licensing owner:** who signs off on yfinance use, or who funds a licensed feed?
- [ ] **Hosting decision:** is Phase 2 on-premises or a private cloud region? This drives the GPU budget.
- [ ] **Model size:** confirm the exact Qwen3 variant and quantization. Narrative quality and latency depend on it.
- [ ] **Coverage scope:** US equities only in Phase 1, or global listings from day one?
- [ ] **Report audience:** internal analysts only, or client-facing? Client-facing needs a compliance review of disclaimers.
- [ ] **Reviewer role:** is a human sign-off required before any report leaves the team?
