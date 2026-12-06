from datetime import datetime, timezone
from time import perf_counter

from veritas.database import AuditRepository
from veritas.evaluation.ollama import OllamaEvaluator
from veritas.models import AuditResult, AuditSummary, ConversationIn
from veritas.policies.engine import PolicyEngine, policy_version


class AuditService:
    def __init__(
        self,
        repository: AuditRepository | None = None,
        engine: PolicyEngine | None = None,
        contextual_evaluator: OllamaEvaluator | None = None,
    ):
        self.repository = repository or AuditRepository()
        self.engine = engine or PolicyEngine()
        self.contextual_evaluator = contextual_evaluator or OllamaEvaluator()

    def audit(self, conversation: ConversationIn) -> AuditResult:
        existing = self.repository.get(conversation.conversation_id)
        if existing is not None:
            prior = AuditResult.model_validate(existing["result"])
            prior.duplicate_submission = True
            return prior

        started = perf_counter()
        deterministic = self.engine.evaluate(conversation)
        contextual = self.contextual_evaluator.evaluate(conversation)
        # Deterministic findings take precedence; deduplicate by policy and turn.
        findings_by_key = {
            (finding.policy_id, finding.turn_index): finding
            for finding in deterministic
        }
        for finding in contextual:
            findings_by_key.setdefault((finding.policy_id, finding.turn_index), finding)
        findings = sorted(findings_by_key.values(), key=lambda f: (f.turn_index, f.policy_id))
        elapsed_ms = (perf_counter() - started) * 1000

        result = AuditResult(
            conversation_id=conversation.conversation_id,
            agent_id=conversation.agent_id,
            audited_at=datetime.now(timezone.utc),
            status="flagged" if findings else "clear",
            findings=findings,
            finding_count=len(findings),
            policy_version=policy_version(),
            processing_ms=round(elapsed_ms, 3),
        )
        stored, inserted = self.repository.insert_if_absent(conversation, result)
        if not inserted:
            stored.duplicate_submission = True
        return stored

    def summary(self) -> AuditSummary:
        return AuditSummary.model_validate(self.repository.aggregate_summary())
