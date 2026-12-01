"""End-to-end test for the main backend happy path."""


def test_register_model_check_history_and_delete(client):
    credentials = {"username": "backend_flow_user", "password": "secure-password"}

    register = client.post("/api/register", json=credentials)
    assert register.status_code == 200

    headers = {"Authorization": f"Bearer {register.json()['token']}"}

    model = client.get("/api/model", headers=headers)
    assert model.status_code == 200
    assert model.json()["version"] == "a2-final"

    prediction = client.post(
        "/api/predictions",
        headers=headers,
        json={
            "mode": "profile",
            "profile": {
                "screen_name": "test_account",
                "followers": 120,
                "following": 150,
                "posts": 900,
                "bio": "Software developer.",
            },
            "tweets": [
                {"text": f"Today I am sharing a normal project update number {i}.", "repost": False}
                for i in range(12)
            ],
        },
    )
    assert prediction.status_code == 200
    result = prediction.json()
    assert result["label"] in {"likely_spam", "likely_genuine", "needs_review"}
    assert 0 <= result["spam_score"] <= 1

    history = client.get("/api/predictions", headers=headers)
    assert history.status_code == 200
    assert len(history.json()) == 1

    delete = client.delete(f"/api/predictions/{result['id']}", headers=headers)
    assert delete.status_code == 204
    assert client.get("/api/predictions", headers=headers).json() == []
