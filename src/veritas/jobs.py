"""Background audit job execution helpers."""

from typing import Any

from veritas.database import AuditRepository
from veritas.models import ConversationIn
from veritas.service import AuditService


def run_audit_job(
    job_id: str,
    conversations: list[ConversationIn],
    repository: AuditRepository,
    service: AuditService,
) -> None:
    processed = 0
    try:
        repository.update_job(job_id, status="running", processed_items=0)
        results: list[dict[str, Any]] = []
        for conversation in conversations:
            results.append(service.audit(conversation).model_dump(mode="json"))
            processed += 1
            repository.update_job(job_id, status="running", processed_items=processed)
        repository.update_job(
            job_id,
            status="completed",
            processed_items=processed,
            result={"count": len(results), "results": results},
            completed=True,
        )
    except Exception as exc:
        repository.update_job(
            job_id,
            status="failed",
            processed_items=processed,
            error=f"{type(exc).__name__}: {exc}"[:500],
            completed=True,
        )
