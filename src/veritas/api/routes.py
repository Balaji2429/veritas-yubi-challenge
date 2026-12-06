from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from veritas.models import BatchAuditIn, ConversationIn
from veritas.jobs import run_audit_job
from veritas.policies.catalog import public_policy_catalog
from veritas.service import AuditService

router = APIRouter(prefix="/api/v1")
service = AuditService()


@router.get("/policies", tags=["policies"])
def policies():
    return {"policy_version": "2026.1", "policies": public_policy_catalog()}


@router.post("/audits", tags=["audits"])
def create_audit(conversation: ConversationIn):
    return service.audit(conversation)


@router.post("/audits/batch", tags=["audits"])
def create_batch_audit(batch: BatchAuditIn):
    results = [service.audit(conversation) for conversation in batch.conversations]
    return {"count": len(results), "results": results}


@router.post("/audits/jobs", status_code=202, tags=["jobs"])
def submit_audit_job(batch: BatchAuditIn, background_tasks: BackgroundTasks):
    job_id = str(uuid4())
    service.repository.create_job(job_id, len(batch.conversations))
    background_tasks.add_task(
        run_audit_job,
        job_id,
        batch.conversations,
        service.repository,
        service,
    )
    return {
        "job_id": job_id,
        "status": "queued",
        "total_items": len(batch.conversations),
        "status_url": f"/api/v1/jobs/{job_id}",
    }


@router.get("/jobs/{job_id}", tags=["jobs"])
def get_audit_job(job_id: str):
    job = service.repository.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Audit job not found")
    return job


@router.get("/audits", tags=["audits"])
def list_audits(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return {
        "count": service.repository.count(),
        "limit": limit,
        "offset": offset,
        "results": service.repository.list_recent(limit, offset),
    }


@router.get("/audits/{conversation_id}", tags=["audits"])
def get_audit(conversation_id: str):
    record = service.repository.get(conversation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    return record["result"]


@router.get("/metrics", tags=["operations"])
def metrics():
    return service.summary()


@router.get("/ready", tags=["operations"])
def readiness():
    """Readiness probe: report ready only when the persistence layer responds."""
    try:
        service.repository.ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Persistence layer unavailable") from exc
    return {"status": "ready", "database": "ok"}
