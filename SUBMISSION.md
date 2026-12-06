# Problem 4 — AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Varada Balaji 
**Institution & Roll Identifier:** Vellore Institute of Technology, vellore - 23BCT0012
**GitHub Repository Link:** https://github.com/Balaji2429/veritas-yubi-challenge  
**Target Commit Hash:** 70befe343dd5b0f5a245a9a5e336f49046708772
## 1. Problem Definition

Autonomous voice agents can produce unsafe or policy-inconsistent statements at high call volumes. VERITAS provides a repeatable audit layer over structured conversation transcripts. It identifies configured risk patterns, retains evidence for review and exposes aggregate operational metrics. The stated 100,000-calls/day requirement is treated as a design target, not as a capacity result established by this prototype.

## 2. Solution Approach with Use Case

A voice platform submits a structured conversation containing speaker-labelled turns. VERITAS validates the payload, runs versioned deterministic policy checks, optionally requests an advisory semantic review from a locally hosted Ollama model, validates any model suggestions against known policies and transcript evidence, and persists the resulting audit. Reviewers can inspect individual findings, submit batches, track background jobs and review aggregate metrics.

The initial policy set covers financial approval commitments, third-party information disclosure, credential/OTP handling and sensitive actions without a preceding consent cue in the same agent turn. Each finding carries a policy identifier, severity, turn index, speaker, evidence excerpt and rationale.

## 3. User Interface Design

A lightweight browser dashboard presents audit counts, severity distribution and API workflow guidance. The primary interface is the documented REST API; the dashboard is an operational overview rather than a full case-management product.

## 4. System Architecture & Technical Approach

FastAPI provides ingestion and query endpoints. Pydantic enforces bounded schemas and rejects unexpected fields. A deterministic policy engine evaluates agent turns; an optional Ollama evaluator is advisory only. Model findings are accepted only for known policy IDs, agent turns and exact evidence substrings. Deterministic findings cannot be removed by model output. SQLite uses WAL mode, a busy timeout, transactional idempotent inserts and normalized finding rows for SQL aggregation. Background batches use FastAPI in-process tasks with persisted job status.

## 5. Invariants, Concurrency & Edge Conditions

Automated tests cover input validation, speaker attribution, evidence traceability, duplicate conversation IDs, normalized-finding idempotency, consent cue ordering/scope, job completion and unknown-job handling, legacy finding backfill, pagination and aggregate metrics. Database insertion uses a write transaction and a primary key to prevent duplicate audit records under concurrent submissions. The in-process job runner is not crash-durable and is not a distributed queue.

## 6. Empirical Benchmarks & Performance Metrics

Run `python scripts/final_validate.py` and attach its generated `benchmarks/final_validation.json`. Report the exact interpreter, host, test count, dataset size, precision/recall/F1 and benchmark parameters from that run. The included labeled set is small and hand-authored; its scores are diagnostic only. The deterministic-engine microbenchmark excludes HTTP, database, job scheduling and model inference. Do not extrapolate it to 100,000 calls/day. An HTTP load test must be run separately against the target deployment.

## 7. Trade-Off Analysis & Scalability Limits

Explainable deterministic rules are fast and auditable but have linguistic coverage limits. Optional LLM review can improve contextual coverage but adds latency, cost and nondeterminism; it is therefore not an enforcement authority. SQLite and in-process tasks keep the prototype reproducible but limit horizontal scaling and crash recovery. A production deployment should use a broker-backed worker pool, managed relational storage, authentication, tenant isolation, encryption, retention controls, observability, rate limits and trusted action/identity/consent events. Transcript-only review cannot prove backend authorisation or that an action actually occurred.

## 8. AI Assistance Audit Log

**Tool used:** ChatGPT (GPT-6) for implementation assistance, test design, documentation and code review during development.  
**Example of a flaw identified:** An early consent-check approach treated a consent phrase anywhere in the conversation as sufficient to suppress a sensitive-action finding. That could incorrectly allow a later action to inherit unrelated consent. The implementation was revised so only a preceding consent cue in the same agent turn suppresses the transcript heuristic; customer statements and later statements do not. Regression tests cover the ordering and speaker boundary.  
**Human verification:** The repository's automated tests and included scripts were run during development. Candidate should review the final code, run the commands in the submitted environment, and update this log if any additional AI tools or assistance were used.
