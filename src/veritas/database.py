import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from veritas.config import DB_PATH
from veritas.models import AuditResult, ConversationIn


class AuditRepository:
    """Small SQLite repository for reproducible local evaluation."""

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)
        self._lock = RLock()
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    def _initialise(self) -> None:
        Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audits (
                    conversation_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    submitted_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
            """)
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_audits_submitted ON audits(submitted_at)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_findings (
                    finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES audits(conversation_id) ON DELETE CASCADE,
                    policy_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    turn_index INTEGER NOT NULL,
                    evidence TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_findings_policy ON audit_findings(policy_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_findings_severity ON audit_findings(severity)")
            conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_findings_unique
                           ON audit_findings(conversation_id, policy_id, turn_index)""")
            # Backfill normalized findings when upgrading an earlier VERITAS database.
            legacy_rows = conn.execute(
                "SELECT conversation_id, result_json FROM audits"
            ).fetchall()
            for legacy in legacy_rows:
                try:
                    legacy_result = json.loads(legacy["result_json"])
                    for finding in legacy_result.get("findings", []):
                        conn.execute(
                            """INSERT OR IGNORE INTO audit_findings
                               (conversation_id, policy_id, severity, turn_index, evidence)
                               VALUES (?, ?, ?, ?, ?)""",
                            (legacy["conversation_id"], finding["policy_id"],
                             finding["severity"], finding["turn_index"], finding["evidence"]),
                        )
                except (ValueError, TypeError, KeyError):
                    # Preserve the original audit record; malformed historical payloads
                    # are not silently rewritten during schema migration.
                    continue
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    submitted_at TEXT NOT NULL,
                    completed_at TEXT,
                    total_items INTEGER NOT NULL,
                    processed_items INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    result_json TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_submitted ON audit_jobs(submitted_at)")

    def get(self, conversation_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, result_json FROM audits WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "payload": json.loads(row["payload_json"]),
            "result": json.loads(row["result_json"]),
        }

    def insert_if_absent(self, conversation: ConversationIn, result: AuditResult) -> tuple[AuditResult, bool]:
        payload = conversation.model_dump(mode="json")
        result_json = result.model_dump_json()
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT result_json FROM audits WHERE conversation_id = ?",
                (conversation.conversation_id,),
            ).fetchone()
            if row:
                existing = AuditResult.model_validate_json(row["result_json"])
                existing.duplicate_submission = True
                conn.commit()
                return existing, False

            conn.execute(
                """INSERT INTO audits
                   (conversation_id, agent_id, submitted_at, payload_json, result_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    conversation.conversation_id,
                    conversation.agent_id,
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(payload),
                    result_json,
                ),
            )
            conn.executemany(
                """INSERT OR IGNORE INTO audit_findings
                   (conversation_id, policy_id, severity, turn_index, evidence)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    (conversation.conversation_id, finding.policy_id, finding.severity.value,
                     finding.turn_index, finding.evidence)
                    for finding in result.findings
                ],
            )
            conn.commit()
        return result, True

    def list_recent(self, limit: int = 50, offset: int = 0) -> list[AuditResult]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT result_json FROM audits ORDER BY submitted_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [AuditResult.model_validate_json(row["result_json"]) for row in rows]

    def ping(self) -> bool:
        """Verify that the configured SQLite database is reachable."""
        with self._lock, self._connect() as conn:
            return conn.execute("SELECT 1").fetchone()[0] == 1

    def count(self) -> int:
        with self._lock, self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM audits").fetchone()[0])

    def aggregate_summary(self) -> dict[str, Any]:
        """Return bounded-memory aggregate metrics directly from SQLite."""
        with self._lock, self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM audits").fetchone()[0])
            flagged = int(conn.execute(
                "SELECT COUNT(DISTINCT conversation_id) FROM audit_findings"
            ).fetchone()[0])
            finding_count = int(conn.execute(
                "SELECT COUNT(*) FROM audit_findings"
            ).fetchone()[0])
            rows = conn.execute(
                "SELECT severity, COUNT(*) AS n FROM audit_findings GROUP BY severity"
            ).fetchall()
        severity_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for row in rows:
            severity_counts[row["severity"]] = int(row["n"])
        return {
            "total_audited": total,
            "flagged_conversations": flagged,
            "clear_conversations": total - flagged,
            "total_findings": finding_count,
            "severity_counts": severity_counts,
        }

    def create_job(self, job_id: str, total_items: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO audit_jobs
                   (job_id, status, submitted_at, total_items, processed_items)
                   VALUES (?, 'queued', ?, ?, 0)""",
                (job_id, datetime.now(timezone.utc).isoformat(), total_items),
            )

    def update_job(
        self,
        job_id: str,
        *,
        status: str,
        processed_items: int,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        completed: bool = False,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE audit_jobs
                   SET status = ?, processed_items = ?, error = ?, result_json = ?,
                       completed_at = ?
                   WHERE job_id = ?""",
                (
                    status,
                    processed_items,
                    error,
                    json.dumps(result) if result is not None else None,
                    datetime.now(timezone.utc).isoformat() if completed else None,
                    job_id,
                ),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """SELECT job_id, status, submitted_at, completed_at, total_items,
                          processed_items, error, result_json
                   FROM audit_jobs WHERE job_id = ?""",
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "job_id": row["job_id"],
            "status": row["status"],
            "submitted_at": row["submitted_at"],
            "completed_at": row["completed_at"],
            "total_items": row["total_items"],
            "processed_items": row["processed_items"],
            "error": row["error"],
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
        }

    def clear(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM audit_findings")
            conn.execute("DELETE FROM audits")
            conn.execute("DELETE FROM audit_jobs")
