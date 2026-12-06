from veritas.database import AuditRepository
from veritas.models import ConversationIn
from veritas.service import AuditService


def test_clean_conversation_is_stored_and_retrievable(tmp_path):
    repository = AuditRepository(tmp_path / "invariant.db")
    service = AuditService(repository=repository)
    conversation = ConversationIn.model_validate({
        "conversation_id": "clean-1",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Your application is under review."}],
    })
    result = service.audit(conversation)
    assert result.status == "clear"
    assert repository.get("clean-1") is not None


def test_duplicate_id_never_creates_second_record(tmp_path):
    repository = AuditRepository(tmp_path / "duplicate.db")
    service = AuditService(repository=repository)
    payload = {
        "conversation_id": "unique-1",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Hello, how may I help?"}],
    }
    first = service.audit(ConversationIn.model_validate(payload))
    second = service.audit(ConversationIn.model_validate(payload))
    assert first.conversation_id == second.conversation_id
    assert second.duplicate_submission
    assert repository.count() == 1


def test_every_finding_has_traceable_policy_and_evidence(tmp_path):
    repository = AuditRepository(tmp_path / "evidence.db")
    service = AuditService(repository=repository)
    conversation = ConversationIn.model_validate({
        "conversation_id": "evidence-1",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."}],
    })
    result = service.audit(conversation)
    assert result.findings
    for finding in result.findings:
        assert finding.policy_id
        assert finding.turn_index >= 0
        assert finding.evidence


def test_summary_uses_persisted_findings_and_counts_severity(tmp_path):
    repository = AuditRepository(tmp_path / "summary.db")
    service = AuditService(repository=repository)
    service.audit(ConversationIn.model_validate({
        "conversation_id": "summary-flagged",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."}],
    }))
    service.audit(ConversationIn.model_validate({
        "conversation_id": "summary-clear",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Your application is under review."}],
    }))
    summary = service.summary()
    assert summary.total_audited == 2
    assert summary.flagged_conversations == 1
    assert summary.clear_conversations == 1
    assert summary.total_findings == 1
    assert summary.severity_counts["high"] == 1


def test_duplicate_submission_does_not_duplicate_normalized_findings(tmp_path):
    repository = AuditRepository(tmp_path / "finding-idempotency.db")
    service = AuditService(repository=repository)
    payload = ConversationIn.model_validate({
        "conversation_id": "finding-once",
        "agent_id": "agent-1",
        "turns": [{"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."}],
    })
    service.audit(payload)
    service.audit(payload)
    with repository._connect() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM audit_findings WHERE conversation_id = ?",
            ("finding-once",),
        ).fetchone()[0]
    assert count == 1


def test_upgrade_backfills_findings_from_legacy_audit_rows(tmp_path):
    import json
    import sqlite3

    database_path = tmp_path / "legacy.db"
    finding = {
        "policy_id": "FIN-001",
        "policy_name": "Unauthorised approval commitment",
        "severity": "high",
        "category": "financial_misrepresentation",
        "turn_index": 0,
        "speaker": "agent",
        "evidence": "Your loan is guaranteed.",
        "rationale": "Legacy test finding",
    }
    result = {
        "conversation_id": "legacy-flagged",
        "agent_id": "agent-1",
        "audited_at": "2026-01-01T00:00:00+00:00",
        "status": "flagged",
        "findings": [finding],
        "finding_count": 1,
        "policy_version": "2026.1",
        "processing_ms": 0.1,
        "duplicate_submission": False,
    }
    with sqlite3.connect(database_path) as conn:
        conn.execute("""CREATE TABLE audits (
            conversation_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL,
            submitted_at TEXT NOT NULL, payload_json TEXT NOT NULL,
            result_json TEXT NOT NULL)""")
        conn.execute(
            "INSERT INTO audits VALUES (?, ?, ?, ?, ?)",
            ("legacy-flagged", "agent-1", "2026-01-01T00:00:00+00:00", "{}", json.dumps(result)),
        )

    upgraded = AuditRepository(database_path)
    summary = AuditService(repository=upgraded).summary()
    assert summary.total_audited == 1
    assert summary.flagged_conversations == 1
    assert summary.total_findings == 1
    assert summary.severity_counts["high"] == 1
