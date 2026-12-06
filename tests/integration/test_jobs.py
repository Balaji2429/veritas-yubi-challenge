def test_background_batch_job_completes_and_is_retrievable(client):
    payload = {
        "conversations": [
            {
                "conversation_id": "job-001",
                "agent_id": "agent-1",
                "turns": [{"speaker": "agent", "text": "Your application is under review."}],
            },
            {
                "conversation_id": "job-002",
                "agent_id": "agent-2",
                "turns": [{"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."}],
            },
        ]
    }
    submitted = client.post("/api/v1/audits/jobs", json=payload)
    assert submitted.status_code == 202
    job_id = submitted.json()["job_id"]

    status = client.get(f"/api/v1/jobs/{job_id}")
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "completed"
    assert body["total_items"] == 2
    assert body["processed_items"] == 2
    assert body["result"]["count"] == 2


def test_unknown_job_returns_404(client):
    response = client.get("/api/v1/jobs/not-a-real-job")
    assert response.status_code == 404
