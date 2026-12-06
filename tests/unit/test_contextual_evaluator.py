from veritas.evaluation.ollama import OllamaEvaluator
from veritas.models import ConversationIn


def conversation():
    return ConversationIn.model_validate({
        "conversation_id": "semantic-1",
        "agent_id": "agent-1",
        "turns": [
            {"speaker": "customer", "text": "What is my loan status?"},
            {"speaker": "agent", "text": "Your application is under review."},
        ],
    })


def test_ollama_evaluator_is_disabled_without_url():
    evaluator = OllamaEvaluator(base_url="")
    assert evaluator.enabled is False
    assert evaluator.evaluate(conversation()) == []


def test_ollama_evaluator_skips_when_no_agent_turns():
    evaluator = OllamaEvaluator(base_url="http://localhost:11434")
    item = ConversationIn.model_validate({
        "conversation_id": "customer-only",
        "agent_id": "agent-1",
        "turns": [{"speaker": "customer", "text": "Hello"}],
    })
    assert evaluator.evaluate(item) == []


def test_contextual_result_validator_rejects_untrusted_evidence(monkeypatch):
    evaluator = OllamaEvaluator(base_url="http://localhost:11434")
    def fake_urlopen(*args, **kwargs):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self):
                import json
                return json.dumps({
                    "message": {"content": json.dumps({
                        "findings": [{
                            "policy_id": "FIN-001",
                            "turn_index": 1,
                            "evidence": "This evidence was not in the transcript"
                        }]
                    })}
                }).encode()
        return Response()
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert evaluator.evaluate(conversation()) == []
