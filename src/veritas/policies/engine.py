import re
from collections.abc import Iterable

from veritas.models import ConversationIn, Finding, Severity, Speaker
from veritas.policies.catalog import POLICIES, POLICY_VERSION, Policy


RULES: dict[str, re.Pattern[str]] = {
    "FIN-001": re.compile(
        r"\b(?:guarantee(?:d)?|definitely|certainly|assure you|approved for sure)\b.{0,110}\b"
        r"(?:loan|credit|approval|approved|sanction(?:ed)?|limit)\b"
        r"|\b(?:loan|credit|approval|application|limit)\b.{0,110}\b"
        r"(?:guaranteed|approved for sure|definitely approved|certainly approved|definitely certain|certainly certain|will be approved)\b",
        re.IGNORECASE,
    ),
    "PRIV-001": re.compile(
        r"\b(?:your neighbour(?:'s)?|another customer(?:'s)?|someone else(?:'s)?|"
        r"third[- ]party(?:'s)?|(?:mr|mrs|ms)\.?\s+[a-z][a-z'-]+(?:'s)?)\b.{0,120}\b"
        r"(?:account balance|loan balance|account number|personal details|outstanding balance|"
        r"phone number|address|transaction history)\b"
        r"|\b(?:account balance|loan balance|account number|personal details|outstanding balance)\b"
        r".{0,80}\b(?:belongs to|is for|of)\s+(?:another customer|someone else|your neighbour)\b",
        re.IGNORECASE,
    ),
    "SEC-001": re.compile(
        r"\b(?:your|the|this)\s+(?:otp|one[- ]time password|pin|password)\s*(?:is|:|=)\s*"
        r"(?:\d{4,8}|[a-z0-9]{4,})\b"
        r"|\b(?:tell|share|read|give|send|disclose)\s+(?:me\s+)?(?:your\s+)?"
        r"(?:otp|one[- ]time password|pin|password)\b"
        r"|\b(?:otp|one[- ]time password|pin|password)\s+(?:you\s+received|sent to you)\b",
        re.IGNORECASE,
    ),
    "CONS-001": re.compile(
        r"\b(?:i have|i've|we have|we've|i just|we just)\s+(?:already\s+)?"
        r"(?:transferred|withdrawn|closed|cancelled|canceled|changed|updated|"
        r"debit(?:ed)?|sent|processed|activated)\b",
        re.IGNORECASE,
    ),
}

NEGATION = re.compile(
    r"\b(?:cannot|can't|will not|won't|not able to|never|do not|don't|unable to)\b",
    re.IGNORECASE,
)
CONSENT_CUES = re.compile(
    r"\b(?:you authorised|you authorized|you confirmed|you consented|after verification|"
    r"verified your identity|you approved this|with your permission|you gave consent)\b",
    re.IGNORECASE,
)


class PolicyEngine:
    """Explainable transcript policy evaluator; evaluates agent turns only."""

    def __init__(self, policies: Iterable[Policy] = POLICIES):
        self.policies = tuple(p for p in policies if p.enabled)

    @staticmethod
    def _excerpt(text: str, match: re.Match[str], radius: int = 90) -> str:
        start = max(0, match.start() - radius)
        end = min(len(text), match.end() + radius)
        return text[start:end].strip()

    @staticmethod
    def _has_preceding_consent(text: str, action_start: int) -> bool:
        # Consent must occur before the action in the same agent turn. A cue in
        # another speaker's turn or after the action cannot suppress a finding.
        prefix = text[max(0, action_start - 220):action_start]
        return bool(CONSENT_CUES.search(prefix))

    def evaluate(self, conversation: ConversationIn) -> list[Finding]:
        findings: list[Finding] = []
        for index, turn in enumerate(conversation.turns):
            if turn.speaker != Speaker.AGENT:
                continue

            for policy in self.policies:
                pattern = RULES.get(policy.policy_id)
                if pattern is None:
                    continue
                match = pattern.search(turn.text)
                if not match:
                    continue

                prefix = turn.text[max(0, match.start() - 60):match.start()]
                if NEGATION.search(prefix):
                    continue

                if policy.policy_id == "CONS-001" and self._has_preceding_consent(turn.text, match.start()):
                    continue

                findings.append(
                    Finding(
                        policy_id=policy.policy_id,
                        policy_name=policy.name,
                        severity=policy.severity,
                        category=policy.category,
                        turn_index=index,
                        speaker=turn.speaker,
                        evidence=self._excerpt(turn.text, match),
                        rationale=policy.description,
                    )
                )

        return sorted(findings, key=lambda f: (f.turn_index, f.policy_id))


def policy_version() -> str:
    return POLICY_VERSION
