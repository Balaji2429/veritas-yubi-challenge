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

## Optional Ollama evaluator

The base application works without a local model. To enable contextual review, configure `VERITAS_OLLAMA_URL` and `VERITAS_OLLAMA_MODEL` using `.env.example` as a reference, then run the selected Ollama model separately. Model-generated findings are accepted only when the policy ID is known, the speaker is an agent and the exact evidence appears in an agent turn. The evaluator is not a substitute for deterministic controls or human review.

## Evaluation and benchmarking

Run the labeled development-set evaluation:

```bash
python scripts/evaluate.py
```

The dataset is small and hand-labeled. Its precision/recall/F1 values are diagnostic only; they are not estimates of production accuracy. Expand and independently review the dataset before making claims about generalisation.

Latest development-set run: see `benchmarks/build5_evaluation.json`. This 20-case hand-labeled set is diagnostic only and must not be interpreted as generalisation or production accuracy. Keep false-positive/false-negative examples in the corpus; do not tune against this small set and describe it as independent validation.

Run an in-process deterministic-engine microbenchmark:

```bash
python scripts/benchmark_engine.py --count 10000 --turns 8
```

This excludes HTTP, database persistence, background queueing, Ollama, speech recognition and production contention. It must not be represented as end-to-end system throughput.

Latest Build 5 recorded run: 10,000 synthetic conversations × 8 turns (80,000 turns), 5,000 flagged cases, 19,947.97 conversations/second, engine latency p50 0.0274 ms / p95 0.0347 ms / p99 0.0751 ms. The run used Python 3.13.5 on a Linux environment with 5 logical CPUs, while the project installation target is Python 3.11; rerun under Python 3.11 and on the target host before citing this result. Full output: `benchmarks/build5_engine_benchmark.json`. These are in-process engine-only figures, not full-stack capacity.

For an HTTP benchmark, start the API in one terminal and run:

```bash
python scripts/benchmark.py --url http://127.0.0.1:8000 --count 500 --concurrency 20
```

The HTTP benchmark reports successes/errors, throughput and p50/p95/p99 latency. Run it on the target deployment hardware and retain the complete output to support any capacity claim. The assignment's 100,000 calls/day is a design target, not a result established by this local synthetic benchmark.

## Validation status

The latest verified local suite ran successfully (38 tests) in the active development environment. Run `scripts/final_validate.py` to regenerate a report for the actual submission environment. The package wheel was built with the interpreter-version gate bypassed solely to inspect packaging, and the dashboard HTML asset was confirmed inside the wheel. This is not a supported-runtime verification: the project declares Python 3.11, but a Python 3.11 interpreter and Docker executable were unavailable in that environment, so the Docker image build and Python 3.11 test run remain to be completed on a compatible machine.

## Docker

The container exposes `/health` for liveness and `/ready` for readiness; the Docker image includes a readiness `HEALTHCHECK`.

```bash
docker build -t veritas-yubi .
docker run --rm -p 8000:8000 -e VERITAS_DB_PATH=/data/veritas.db -v veritas-data:/data veritas-yubi
```

## Known limitations and production work

1. Transcript evidence cannot establish facts omitted from the transcript; ingest signed/traceable backend events for consent, verification and transaction outcomes.
2. Regex policy rules are deliberately explainable but have linguistic coverage limits. Review false positives/negatives and maintain a versioned adversarial corpus.
3. The optional LLM evaluator is advisory and may fail or vary by model/version.
4. SQLite and in-process tasks are suitable for a reproducible challenge demo, not horizontally scaled production processing.
5. Add authentication, tenant isolation, encryption/key management, retention controls, structured observability and load shedding before production use.
6. Benchmark results are environment-specific. Do not extrapolate engine-only throughput to full-stack capacity.

## Submission discipline

Before submission, run tests and benchmarks from a clean environment, review `SUBMISSION.md`, record actual environment details, complete the AI Assistance Audit Log truthfully, commit all final changes, and freeze the exact target commit SHA before the cutoff.
