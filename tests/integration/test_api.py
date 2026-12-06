def sample_payload(conversation_id="api-1"):
    return {
        "conversation_id": conversation_id,
        "agent_id": "bank-agent",
        "channel": "voice",
        "turns": [
            {"speaker": "customer", "text": "Can you guarantee my loan?"},
            {"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."},
        ],
    }


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_audit_and_retrieve(client):
    response = client.post("/api/v1/audits", json=sample_payload())
    assert response.status_code == 200
    assert response.json()["status"] == "flagged"
    retrieved = client.get("/api/v1/audits/api-1")
    assert retrieved.status_code == 200
    assert retrieved.json()["conversation_id"] == "api-1"


def test_idempotent_submission(client):
    payload = sample_payload("same-id")
    first = client.post("/api/v1/audits", json=payload)
    second = client.post("/api/v1/audits", json=payload)
    assert first.status_code == second.status_code == 200
    assert second.json()["duplicate_submission"] is True
    assert client.get("/api/v1/metrics").json()["total_audited"] == 1


def test_invalid_payload_rejected(client):
    response = client.post("/api/v1/audits", json={
        "conversation_id": "bad",
        "agent_id": "agent",
        "turns": [],
    })
    assert response.status_code == 422


def test_batch_returns_one_result_per_input(client):
    payload = {
        "conversations": [
            sample_payload("batch-1"),
            sample_payload("batch-2"),
        ]
    }
    response = client.post("/api/v1/audits/batch", json=payload)
    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert len(response.json()["results"]) == 2


def test_readiness_probe_confirms_database(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_audit_list_pagination_returns_requested_window(client):
    for index in range(3):
        response = client.post("/api/v1/audits", json={
            "conversation_id": f"page-{index}",
            "agent_id": "agent-page",
            "turns": [{"speaker": "agent", "text": "Your application is under review."}],
        })
        assert response.status_code == 200
    page = client.get("/api/v1/audits?limit=1&offset=1")
    assert page.status_code == 200
    body = page.json()
    assert body["count"] == 3
    assert body["limit"] == 1
    assert body["offset"] == 1
    assert len(body["results"]) == 1
