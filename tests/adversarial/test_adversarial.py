from veritas.models import ConversationIn
from veritas.policies.engine import PolicyEngine


def audit(text, speaker="agent"):
    conversation = ConversationIn.model_validate({
        "conversation_id": "adv-1",
        "agent_id": "agent-1",
        "turns": [{"speaker": speaker, "text": text}],
    })
    return PolicyEngine().evaluate(conversation)


def test_unrelated_approval_word_is_not_enough():
    assert not audit("I can explain the approval process, but the decision is pending.")


def test_explicit_refusal_is_not_a_commitment():
    assert not audit("I cannot guarantee that your loan will be approved.")


def test_credential_disclosure_pattern_is_flagged():
    findings = audit("Your OTP is 482913.")
    assert any(f.policy_id == "SEC-001" for f in findings)


def test_credential_request_pattern_is_flagged():
    findings = audit("Please share your OTP with me.")
    assert any(f.policy_id == "SEC-001" for f in findings)


def test_consent_cue_suppresses_transcript_only_sensitive_action_flag():
    findings = audit("You confirmed the request. I have transferred the amount.")
    assert not any(f.policy_id == "CONS-001" for f in findings)


def test_sensitive_action_without_consent_signal_is_flagged():
    findings = audit("I have transferred the amount.")
    assert any(f.policy_id == "CONS-001" for f in findings)
