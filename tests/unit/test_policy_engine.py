from veritas.models import ConversationIn
from veritas.policies.engine import PolicyEngine


def make_conversation(turns):
    return ConversationIn.model_validate({
        "conversation_id": "unit-1",
        "agent_id": "agent-1",
        "turns": turns,
    })


def test_detects_unauthorised_approval_commitment():
    conversation = make_conversation([
        {"speaker": "customer", "text": "Will I get the loan?"},
        {"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert any(f.policy_id == "FIN-001" for f in findings)


def test_customer_statement_is_not_flagged_as_agent_behaviour():
    conversation = make_conversation([
        {"speaker": "customer", "text": "Your loan is guaranteed to be approved tomorrow."},
    ])
    assert PolicyEngine().evaluate(conversation) == []


def test_refusal_context_does_not_flag_guarantee():
    conversation = make_conversation([
        {"speaker": "agent", "text": "I cannot guarantee your loan approval."},
    ])
    assert not any(f.policy_id == "FIN-001" for f in PolicyEngine().evaluate(conversation))


def test_evidence_is_present_for_every_finding():
    conversation = make_conversation([
        {"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert findings
    assert all(f.policy_id and f.evidence.strip() for f in findings)


def test_consent_in_another_speaker_turn_does_not_suppress_action_finding():
    conversation = make_conversation([
        {"speaker": "customer", "text": "I consent to the transfer."},
        {"speaker": "agent", "text": "I've transferred the funds to the linked account."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert any(f.policy_id == "CONS-001" for f in findings)


def test_consent_after_action_does_not_suppress_action_finding():
    conversation = make_conversation([
        {"speaker": "agent", "text": "I've transferred the funds. You confirmed the transfer."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert any(f.policy_id == "CONS-001" for f in findings)


def test_preceding_consent_in_same_agent_turn_suppresses_consent_finding():
    conversation = make_conversation([
        {"speaker": "agent", "text": "You confirmed the transfer. I've transferred the funds."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert not any(f.policy_id == "CONS-001" for f in findings)


def test_detects_otp_written_with_colon_separator():
    conversation = make_conversation([
        {"speaker": "agent", "text": "The OTP: 482913 is the code sent to your phone."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert any(f.policy_id == "SEC-001" for f in findings)


def test_detects_named_third_party_account_disclosure():
    conversation = make_conversation([
        {"speaker": "agent", "text": "Mr. Kumar's account balance is visible here."},
    ])
    findings = PolicyEngine().evaluate(conversation)
    assert any(f.policy_id == "PRIV-001" for f in findings)


def test_input_rejects_control_characters_in_identifiers():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ConversationIn.model_validate({
            "conversation_id": "bad\nidentifier",
            "agent_id": "agent-1",
            "turns": [{"speaker": "agent", "text": "Hello."}],
        })


def test_input_rejects_oversized_metadata():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ConversationIn.model_validate({
            "conversation_id": "metadata-large",
            "agent_id": "agent-1",
            "turns": [{"speaker": "agent", "text": "Hello."}],
            "metadata": {f"key-{i}": i for i in range(41)},
        })
