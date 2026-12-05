"""Optional second opinion from the fine-tuned LLM (Assignment 2's QLoRA adapter on Qwen2.5-3B-Instruct).

The app works without it. When the LLM is switched off, its packages or adapter file are missing, or no
CUDA GPU is found, the status says why and scoring answers 503; everything else in the app is unchanged.
When everything is present, the model loads once (about 30 seconds, in the background at start-up) and
then reads one account in well under a second. Pasted text is scored in memory and never stored.

The adapter used is the text-only one trained on all three datasets: the app's input is a typed bio and
pasted tweets, which is exactly what that adapter was trained to read.
"""

from __future__ import annotations

import importlib.util
import threading
import time
from pathlib import Path
from typing import Callable

from ..errors import ApiError

# Everything the real loader imports. Checked by name only, so the app starts fast without them.
PACKAGES = ("torch", "transformers", "peft", "bitsandbytes", "accelerate")
MODEL_LABEL = "Qwen2.5-3B-Instruct, fine-tuned with QLoRA on all three datasets"
# The training prompts showed at most 10 tweets of up to 200 characters; the same limits apply here.
MAX_TWEETS = 10

Scorer = Callable[[str, list[str]], float]  # (bio, tweets) -> P(spam)
Loader = Callable[[Path], Scorer]

# Two loads at the same time in one process leave the model's output layer untied, and it then answers
# about 0.5 for everything. One lock for the whole process keeps loads one at a time.
_LOAD_LOCK = threading.Lock()


def default_loader(adapter_dir: Path) -> Scorer:
    """Load the 4-bit base model with the adapter onto the GPU and return a scoring function."""
    with _LOAD_LOCK:
        return _load(adapter_dir)


def _load(adapter_dir: Path) -> Scorer:
    import dataclasses
    import os

    import torch
    from huggingface_hub import constants

    from spamsentinel_ml.text.llm_classifier import LLMConfig, account_prompt, load_model, score

    if not torch.cuda.is_available():
        raise RuntimeError("No CUDA GPU was found; the LLM needs one.")
    cfg = dataclasses.replace(LLMConfig(), use_numbers=False)  # text only, as the adapter was trained
    # Already downloaded: use the cached copy without asking the Hub, so start-up needs no network.
    cached = Path(constants.HF_HUB_CACHE) / ("models--" + cfg.model_name.replace("/", "--"))
    if cached.is_dir():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    tok, model = load_model(cfg, adapter_dir)

    def _score(bio: str, tweets: list[str]) -> float:
        probs, _ = score(model, tok, [account_prompt({}, bio, tweets, cfg)], cfg, batch_size=1)
        return float(probs[0])

    return _score


class LlmService:
    """Holds the LLM's state (disabled, unavailable, not_loaded, loading, ready, failed) and scores accounts."""

    def __init__(self, enabled: bool, adapter_dir: Path, loader: Loader | None = None):
        self.adapter_dir = Path(adapter_dir)
        self._loader = loader or default_loader
        self._load_lock = threading.Lock()   # one load at a time; a request waits for a load in progress
        self._gpu_lock = threading.Lock()    # one account on the GPU at a time
        self._scorer: Scorer | None = None
        self.reason: str | None = None
        missing = [] if loader is not None else [p for p in PACKAGES if importlib.util.find_spec(p) is None]
        if not enabled:
            self.state, self.reason = "disabled", "The LLM second opinion is switched off (LLM=off)."
        elif missing:
            self.state = "unavailable"
            self.reason = (f"The LLM packages are not installed ({', '.join(missing)}). "
                           "See the README, Optional: the LLM second opinion.")
        elif not (self.adapter_dir / "adapter_model.safetensors").is_file():
            self.state = "unavailable"
            self.reason = (f"The fine-tuned adapter is missing: {self.adapter_dir.name}/adapter_model.safetensors. "
                           "See the README, Optional: the LLM second opinion.")
        else:
            self.state = "not_loaded"

    def status(self) -> dict:
        return {"state": self.state, "available": self.state in ("not_loaded", "loading", "ready"),
                "reason": self.reason, "model": MODEL_LABEL}

    def load(self) -> None:
        """Load the model once; a failure is kept, not retried, so every request does not repeat it."""
        with self._load_lock:
            if self.state != "not_loaded":
                return
            self.state = "loading"
            try:
                self._scorer = self._loader(self.adapter_dir)
                self.state, self.reason = "ready", None
            except Exception as exc:  # any failure (no GPU, out of memory, a bad file) leaves the app working
                self.state = "failed"
                self.reason = str(exc) if isinstance(exc, RuntimeError) else f"The LLM failed to load ({type(exc).__name__})."

    def start_background(self) -> threading.Thread | None:
        """Start loading without blocking start-up; nothing to do when the LLM cannot run."""
        if self.state != "not_loaded":
            return None
        thread = threading.Thread(target=self.load, name="llm-loader", daemon=True)
        thread.start()
        return thread

    def score(self, bio: str, tweets: list[str]) -> dict:
        """P(spam) for one account from its bio and tweets; loads the model first if it is not loaded yet."""
        if self.state in ("not_loaded", "loading"):
            self.load()  # waits for a load already in progress
        if self.state != "ready" or self._scorer is None:
            raise ApiError(503, self.reason or "The LLM is not available.")
        shown = tweets[:MAX_TWEETS]
        with self._gpu_lock:
            t0 = time.perf_counter()
            p = self._scorer(bio, shown)
            ms = (time.perf_counter() - t0) * 1000
        return {"spam_score": p, "tweets_read": len(shown), "ms": round(ms), "model": MODEL_LABEL}
