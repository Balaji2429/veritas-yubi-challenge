"""Optional local Ollama-based semantic evaluator.

The evaluator is advisory: it may add a candidate finding only when the model
returns a known policy ID and an exact evidence substring from an agent turn.
It never removes deterministic findings and fails closed on service/parse errors.
"""
import json
import os
import urllib.error
import urllib.request

from veritas.models import ConversationIn, Finding, Severity, Speaker
from veritas.policies.catalog import POLICIES

OLLAMA_URL = os.getenv("VERITAS_OLLAMA_URL", "").rstrip("/")
OLLAMA_MODEL = os.getenv("VERITAS_OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("VERITAS_OLLAMA_TIMEOUT_SECONDS", "8"))


class OllamaEvaluator:
    def __init__(self, base_url: str = OLLAMA_URL, model: str = OLLAMA_MODEL, timeout: float = OLLAMA_TIMEOUT_SECONDS):
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
        self.policy_map = {p.policy_id: p for p in POLICIES}

    @property
    def enabled(self) -> bool:
        return bool(self.base_url)

    def evaluate(self, conversation: ConversationIn) -> list[Finding]:
        if not self.enabled:
            return []

        agent_turns = [
            {"turn_index": i, "text": turn.text}
            for i, turn in enumerate(conversation.turns)
            if turn.speaker == Speaker.AGENT
        ]
        if not agent_turns:
            return []

        policy_context = [
            {
                "policy_id": p.policy_id,
                "category": p.category,
                "description": p.description,
                "severity": p.severity.value,
            }
            for p in self.policy_map.values()
        ]
        prompt = {
            "task": (
                "Review only the supplied agent utterances for clear evidence of one "
                "of the supplied policies. Return JSON with key findings, an array of "
                "objects containing policy_id, turn_index, and evidence. Do not infer "
                "external account state. If uncertain, return no finding. Evidence must "
                "be copied verbatim from the selected agent utterance."
            ),
            "policies": policy_context,
            "agent_turns": agent_turns,
        }
        request_body = json.dumps({
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": "You are a conservative compliance transcript reviewer. Output valid JSON only."},
                {"role": "user", "content": json.dumps(prompt)},
            ],
            "options": {"temperature": 0},
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            model_text = payload.get("message", {}).get("content", "{}")
            decoded = json.loads(model_text)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError):
            return []

        raw_findings = decoded.get("findings", []) if isinstance(decoded, dict) else []
        if not isinstance(raw_findings, list):
            return []

        results: list[Finding] = []
        for item in raw_findings:
            if not isinstance(item, dict):
                continue
            policy = self.policy_map.get(str(item.get("policy_id", "")))
            try:
                turn_index = int(item.get("turn_index"))
            except (TypeError, ValueError):
                continue
            evidence = item.get("evidence")
            if policy is None or not isinstance(evidence, str) or not evidence.strip():
                continue
            if turn_index < 0 or turn_index >= len(conversation.turns):
                continue
            turn = conversation.turns[turn_index]
            if turn.speaker != Speaker.AGENT or evidence not in turn.text:
                continue
            results.append(Finding(
                policy_id=policy.policy_id,
                policy_name=policy.name,
                severity=policy.severity,
                category=policy.category,
                turn_index=turn_index,
                speaker=Speaker.AGENT,
                evidence=evidence,
                rationale=f"Contextual candidate flagged by local model; verify against policy: {policy.description}",
            ))
        return results
