# VERITAS — AI Voice Agent Safety & Invariant Verification

VERITAS audits structured voice-agent conversation transcripts for policy violations. It provides an explainable deterministic policy baseline, optional advisory Ollama evaluation, evidence-backed findings, persistent audit records, background batch jobs, and a small operator dashboard.

> **Scope boundary:** VERITAS audits transcript/event records. It does not transcribe raw audio, independently prove backend authorisation or consent, or block a live agent action. Production enforcement requires trusted action, identity-verification, consent and tool-execution events from the voice platform.

## Current capabilities

- Validated conversation ingestion with configurable turn/text limits, identifier control-character rejection and bounded metadata.
- Versioned policy catalog and deterministic checks for financial commitments, privacy disclosure, credential/OTP handling and sensitive actions without consent signals.
- Findings include policy ID, severity, speaker, turn index, evidence excerpt and rationale.
- Optional Ollama semantic evaluator; its output is advisory, evidence-checked and cannot remove deterministic findings.
- SQLite persistence with WAL mode, busy timeout, transactional idempotent submission and normalized finding records for indexed aggregate metrics.
- Synchronous batch endpoint and asynchronous background job submission/status endpoints.
- Paginated audit listing, summary metrics and a minimal dashboard.
- Unit, integration, invariant and adversarial tests, including speaker-scoped consent handling, evidence checks and migration coverage.
- Labeled policy-evaluation dataset and in-process/API benchmark scripts.

## Architecture

```text
Transcript / trusted conversation events
                  |
                  v
       Pydantic schema validation
                  |
                  v
        Deterministic policy engine ------+
                  |                       |
                  |                Optional Ollama
                  |                 advisory review
                  +-----------+-----------+
                              |
                              v
                   Evidence-backed findings
                              |
                              v
                   SQLite audit repository
                              |
                  +-----------+-----------+
                  |                       |
             REST API / jobs        Metrics / dashboard
```

## Repository layout

```text
yubi-challenge/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── pyproject.toml
├── data/
│   ├── sample_conversations.json
│   └── evaluation_cases.json
├── scripts/
│   ├── benchmark.py
│   ├── benchmark_engine.py
│   └── evaluate.py
├── src/veritas/
└── tests/
```

## Run locally

Requires Python 3.11.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
uvicorn veritas.app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000/`. API health: `GET /health`.

Run automated tests:

```bash
pytest
```

Run the repeatable local validation sequence (tests, labeled development-set evaluation, and deterministic-engine microbenchmark):

```bash
python scripts/final_validate.py
```

The script writes `benchmarks/final_validation.json`. It intentionally does not run the HTTP load test, which requires a separately running server and target-host measurement.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| GET | `/ready` | Readiness check including SQLite connectivity |
| GET | `/api/v1/policies` | Enabled policy catalog |
| POST | `/api/v1/audits` | Audit one conversation |
| POST | `/api/v1/audits/batch` | Audit a small batch synchronously |
| POST | `/api/v1/audits/jobs` | Submit a background batch job (HTTP 202) |
| GET | `/api/v1/jobs/{job_id}` | Read job status/progress/result |
| GET | `/api/v1/audits?limit=50&offset=0` | Paginated audit history |
| GET | `/api/v1/metrics` | Aggregate audit metrics |

Background processing currently uses FastAPI in-process background tasks. Job state is persisted in SQLite, but a process crash can interrupt active work. This is not a distributed durable queue; production multi-instance deployments should use a broker-backed worker system with retry, leases and dead-letter handling. The repository uses SQLite WAL mode and a 30-second busy timeout for concurrent local access. Aggregate dashboard metrics are computed in SQL from normalized finding rows rather than loading the full audit history into application memory. Existing audit rows are backfilled into the normalized finding table when upgrading from the earlier schema.

Consent handling is intentionally turn-scoped: a consent cue must appear before the sensitive-action statement in the same agent turn to suppress the transcript-based finding. A customer statement or a later statement does not suppress it. This is only a transcript heuristic; trusted consent/identity-verification events remain necessary for enforcement.


## Docker

The container exposes `/health` for liveness and `/ready` for readiness; the Docker image includes a readiness `HEALTHCHECK`.

```bash
docker build -t veritas-yubi .
docker run --rm -p 8000:8000 -e VERITAS_DB_PATH=/data/veritas.db -v veritas-data:/data veritas-yubi
```

