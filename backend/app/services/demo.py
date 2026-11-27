"""Demo data helpers; this part seeds the admin demo user."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..security import hash_pw
from ..tables import Batch, BatchAccount, User
from .batches import expiry_for, purge_expired
from .registry import ModelStore

DEMO_NAME = "Demo batch"


def seed_demo_user(db: Session, settings: Settings) -> User:
    """Create the admin user 'demo' if missing (safe to run on every startup)."""
    user = db.scalar(select(User).where(User.username == "demo"))
    if user is None:
        salt = secrets.token_bytes(16)
        user = User(username="demo", pw=hash_pw(settings.demo_password, salt), salt=salt.hex(), is_admin=True)
        db.add(user)
        db.commit()
    return user


def make_demo_batch(bundle: dict, n: int = 40, seed: int = 42) -> pd.DataFrame:
    """Synthetic accounts: half spam, half genuine, each feature uniform between the class's q1 and q3 (never real rows)."""
    rng = np.random.default_rng(seed)
    names = list(bundle["features"])
    meta = {m["name"]: m for m in bundle["feature_meta"]}
    rows = []
    for i in range(n):
        cls = "spam" if i % 2 == 0 else "genuine"
        row = {"account_ref": f"demo-{i + 1:02d}"}
        for f in names:
            ref = bundle["reference"][f][cls]
            v = float(rng.uniform(min(ref["q1"], ref["q3"]), max(ref["q1"], ref["q3"])))
            m = meta[f]
            if m.get("integer") or m.get("binary"):
                v = float(round(v))
            rng_ = m.get("valid_range") or {}
            lo, hi = rng_.get("min"), rng_.get("max")
            v = min(max(v, lo if lo is not None else v), hi if hi is not None else v)
            row[f] = v
        rows.append(row)
    return pd.DataFrame(rows, columns=["account_ref"] + names)


def ensure_demo_batch(db: Session, store: ModelStore, settings: Settings) -> None:
    """Give the demo user a fresh unscored 'Demo batch' whenever it is missing or expired."""
    purge_expired(db)
    user = db.scalar(select(User).where(User.username == "demo"))
    if user is None or db.scalar(select(Batch.id).where(Batch.user_id == user.id, Batch.name == DEMO_NAME)) is not None:
        return
    loaded = store.active(db)
    frame = make_demo_batch(loaded.bundle)
    created = datetime.now(timezone.utc).replace(tzinfo=None)
    names = [c for c in frame.columns if c != "account_ref"]
    batch = Batch(user_id=user.id, name=DEMO_NAME, created=created, expires_at=expiry_for(created), total=len(frame),
                  model_version=loaded.version.id,  # as for an upload: the version that built the rows scores them
                  rejected_json=json.dumps({"rejected_rows": [], "rejected_total": 0}))
    batch.accounts = [BatchAccount(row=i + 1, account_ref=r["account_ref"],
                                   features_json=json.dumps({f: float(r[f]) for f in names}))
                      for i, (_, r) in enumerate(frame.iterrows())]
    db.add(batch)
    db.commit()
