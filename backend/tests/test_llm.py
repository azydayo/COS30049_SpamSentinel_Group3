"""The optional LLM second opinion: status, scoring with a fake model, validation and privacy.

A real model needs a CUDA GPU and the LLM packages, so these tests inject a fake loader. The one test
that loads the real model (test_real_llm_scores_on_gpu) runs only where all of that is present.
"""

import importlib.util
import threading
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.llm import MAX_TWEETS, LlmService
from app.tables import Prediction

REPO = Path(__file__).resolve().parents[2]
ADAPTER = REPO / "models" / "llm_lora_pooled_text"

PROFILE = {"screen_name": "test_account", "followers": 120, "following": 150, "posts": 900, "bio": "Coffee and code"}
TWEETS = [{"text": f"Today I am sharing a normal project update number {i}.", "repost": False} for i in range(12)]
BODY = {"mode": "profile", "profile": PROFILE, "tweets": TWEETS}


def auth(client) -> dict:
    token = client.post("/api/login", json={"username": "demo", "password": "spamsentinel-demo"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


class FakeModel:
    """Records what it was asked and returns a fixed P(spam)."""

    def __init__(self, p: float = 0.9):
        self.p = p
        self.calls: list[tuple[str, list[str]]] = []
        self.loads = 0

    def loader(self, adapter_dir: Path):
        self.loads += 1

        def score(bio: str, tweets: list[str]) -> float:
            self.calls.append((bio, tweets))
            return self.p
        return score


def adapter_dir(tmp_path: Path) -> Path:
    """A folder that looks like an adapter (the fake loader never reads it)."""
    (tmp_path / "adapter_model.safetensors").write_bytes(b"fake")
    return tmp_path


def install(client, service: LlmService) -> None:
    client.app.state.llm = service


# ---- Status --------------------------------------------------------------------------------

def test_llm_is_off_unless_enabled(client):
    # Tests build Settings directly, so the LLM is off: the app must still answer clearly.
    status = client.get("/api/llm", headers=auth(client)).json()
    assert status["state"] == "disabled"
    assert status["available"] is False
    assert "switched off" in status["reason"]


def test_status_needs_sign_in(client):
    assert client.get("/api/llm").status_code == 401


def test_missing_adapter_is_reported(tmp_path):
    service = LlmService(enabled=True, adapter_dir=tmp_path, loader=FakeModel().loader)
    assert service.status()["state"] == "unavailable"
    assert "adapter_model.safetensors" in service.status()["reason"]


def test_missing_packages_are_reported(tmp_path, monkeypatch):
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "peft" else real(name, *a))
    service = LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path))
    assert service.status()["state"] == "unavailable"
    assert "peft" in service.status()["reason"]


def test_ready_after_loading(tmp_path):
    fake = FakeModel()
    service = LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=fake.loader)
    assert service.status()["state"] == "not_loaded" and service.status()["available"] is True
    service.load()
    assert service.status()["state"] == "ready"
    service.load()
    assert fake.loads == 1  # loaded once only


def test_a_failed_load_is_reported_and_not_retried(tmp_path):
    calls = []

    def broken(_):
        calls.append(1)
        raise RuntimeError("No CUDA GPU was found; the LLM needs one.")

    service = LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=broken)
    service.load()
    assert service.status() == {**service.status(), "state": "failed", "available": False,
                                "reason": "No CUDA GPU was found; the LLM needs one."}
    service.load()
    assert len(calls) == 1


def test_background_loading_finishes(tmp_path):
    done = threading.Event()
    fake = FakeModel()

    def slow_loader(path):
        scorer = fake.loader(path)
        done.set()
        return scorer

    service = LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=slow_loader)
    thread = service.start_background()
    assert thread is not None
    thread.join(timeout=5)
    assert done.is_set() and service.status()["state"] == "ready"


def test_background_loading_is_skipped_when_unavailable(tmp_path):
    assert LlmService(enabled=False, adapter_dir=tmp_path).start_background() is None


# ---- Scoring -------------------------------------------------------------------------------

def test_score_returns_the_llm_opinion(client, tmp_path):
    fake = FakeModel(p=0.9)
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=fake.loader))

    res = client.post("/api/llm/score", json=BODY, headers=auth(client))

    assert res.status_code == 200
    body = res.json()
    assert body["spam_score"] == pytest.approx(0.9)
    assert body["label"] == "likely_spam"
    assert body["review_band"] == {"low": 0.35, "high": 0.65}
    assert body["tweets_read"] == MAX_TWEETS
    assert "Qwen2.5-3B" in body["model"]
    bio, tweets = fake.calls[0]
    assert bio == "Coffee and code"
    assert tweets == [t["text"] for t in TWEETS[:MAX_TWEETS]]  # the prompt shows the first 10, as in training


@pytest.mark.parametrize("p,label", [(0.2, "likely_genuine"), (0.5, "needs_review"), (0.35, "needs_review"),
                                     (0.66, "likely_spam")])
def test_label_uses_the_same_band_as_the_main_model(client, tmp_path, p, label):
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=FakeModel(p).loader))
    assert client.post("/api/llm/score", json=BODY, headers=auth(client)).json()["label"] == label


def test_label_follows_the_users_saved_cutoff(client, tmp_path):
    headers = auth(client)
    assert client.put("/api/settings", json={"cutoff": 0.8}, headers=headers).status_code == 200
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=FakeModel(0.7).loader))
    body = client.post("/api/llm/score", json=BODY, headers=headers).json()
    assert body["review_band"] == {"low": pytest.approx(0.65), "high": pytest.approx(0.95)}
    assert body["label"] == "needs_review"


def test_score_loads_the_model_on_first_use(client, tmp_path):
    fake = FakeModel()
    service = LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=fake.loader)
    install(client, service)
    assert service.status()["state"] == "not_loaded"
    assert client.post("/api/llm/score", json=BODY, headers=auth(client)).status_code == 200
    assert service.status()["state"] == "ready"


def test_unavailable_llm_answers_503_with_the_reason(client):
    res = client.post("/api/llm/score", json=BODY, headers=auth(client))
    assert res.status_code == 503
    assert "switched off" in res.json()["detail"]


def test_failed_llm_answers_503(client, tmp_path):
    def broken(_):
        raise RuntimeError("No CUDA GPU was found; the LLM needs one.")
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=broken))
    res = client.post("/api/llm/score", json=BODY, headers=auth(client))
    assert res.status_code == 503
    assert res.json()["detail"] == "No CUDA GPU was found; the LLM needs one."


# ---- Validation and privacy -----------------------------------------------------------------

def test_features_mode_is_refused(client, tmp_path):
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=FakeModel().loader))
    res = client.post("/api/llm/score", json={"mode": "features", "features": {}}, headers=auth(client))
    assert res.status_code == 422
    assert res.json()["field"] == "mode"


@pytest.mark.parametrize("tweets", [[], [{"text": "   ", "repost": False}], [{"text": "x" * 1001, "repost": False}]])
def test_bad_tweets_are_refused_before_the_llm_runs(client, tmp_path, tweets):
    fake = FakeModel()
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=fake.loader))
    res = client.post("/api/llm/score", json={**BODY, "tweets": tweets}, headers=auth(client))
    assert res.status_code == 422 and res.json()["field"] == "tweets"
    assert fake.calls == []


def test_score_needs_sign_in(client):
    assert client.post("/api/llm/score", json=BODY).status_code == 401


def test_nothing_is_stored(client, tmp_path):
    install(client, LlmService(enabled=True, adapter_dir=adapter_dir(tmp_path), loader=FakeModel().loader))
    with Session(client.app.state.engine) as db:
        before = db.scalar(select(func.count()).select_from(Prediction))
    assert client.post("/api/llm/score", json=BODY, headers=auth(client)).status_code == 200
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(Prediction)) == before


# ---- The real model, only where it can run ---------------------------------------------------

def _gpu_ready() -> bool:
    if importlib.util.find_spec("torch") is None or not (ADAPTER / "adapter_model.safetensors").is_file():
        return False
    import torch
    return torch.cuda.is_available()


@pytest.mark.skipif(not _gpu_ready(), reason="needs a CUDA GPU, the LLM packages and the adapter file")
def test_real_llm_scores_on_gpu():
    service = LlmService(enabled=True, adapter_dir=ADAPTER)
    spam = service.score("Best deals online!!", [f"WIN a FREE iPhone now!!! Click http://bit.ly/x{i} #giveaway" for i in range(10)])
    normal = service.score("Software developer.", ["Great hike this morning", "Coffee number three today",
                                                   "Our team shipped the release, proud of everyone"])
    assert spam["spam_score"] > 0.5 > normal["spam_score"]


def test_importing_the_app_in_tests_never_starts_a_real_load():
    # app.main builds a module-level app at import; tests must not load a 3-billion-parameter model behind
    # their back (on a GPU machine a second, concurrent load also corrupts the real-model test).
    import app.main
    assert app.main.app.state.llm.status()["state"] == "disabled"
