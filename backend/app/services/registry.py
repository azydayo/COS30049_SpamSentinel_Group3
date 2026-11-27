"""ModelStore: reads the registry file, loads bundles (cached) and tracks the active version."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from spamsentinel_ml.export import load_bundle
from spamsentinel_ml.registry import ModelVersion, contract_problems, read_registry

from ..config import Settings
from ..errors import ApiError
from ..tables import Setting

log = logging.getLogger(__name__)


@dataclass
class LoadedModel:
    """A registry entry together with its loaded bundle."""

    version: ModelVersion
    bundle: dict


class ModelStore:
    """Finds, loads and caches model versions; the active id lives in the settings table."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._cache: dict[str, LoadedModel] = {}

    def versions(self) -> list[ModelVersion]:
        """All versions in the registry file (read fresh so edits show up); 503 if it is unreadable."""
        try:
            return read_registry(self.settings.registry_path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("cannot read model registry: %s", exc)
            raise ApiError(503, "The model registry could not be read.")

    def active_id(self, db: Session) -> str | None:
        """Database setting first, then ACTIVE_MODEL, then the first passed version."""
        row = db.scalar(select(Setting).where(Setting.key == "active_model", Setting.user_id.is_(None)))
        if row is not None:
            return row.value
        if self.settings.active_model:
            return self.settings.active_model
        return next((v.id for v in self.versions() if v.status == "passed"), None)

    def get(self, version_id: str) -> LoadedModel:
        """Load a version by id (cached); 503 if it is unknown or its file will not load."""
        if version_id in self._cache:
            return self._cache[version_id]
        version = next((v for v in self.versions() if v.id == version_id), None)
        if version is None:
            raise ApiError(503, f"Model version '{version_id}' is not in the registry.")
        if version.status != "passed":
            raise ApiError(503, f"Model version '{version_id}' failed its checks and cannot be served.")
        path = self.settings.registry_path.parent / version.file
        try:
            bundle = load_bundle(path)
        except Exception as exc:  # a missing or corrupt file must not crash the app
            log.warning("cannot load model %s from %s: %s", version_id, path, exc)
            raise ApiError(503, "The model is not available right now.")
        problems = contract_problems(bundle)
        if problems:
            raise ApiError(503, "The model file does not meet the contract (" + "; ".join(problems) + ").")
        loaded = LoadedModel(version=version, bundle=bundle)
        self._cache[version_id] = loaded
        return loaded

    def active(self, db: Session) -> LoadedModel:
        """The model used for new checks; 503 when none loads."""
        vid = self.active_id(db)
        if vid is None:
            raise ApiError(503, "No model is available right now.")
        return self.get(vid)

    def set_active(self, db: Session, version_id: str) -> None:
        """Make a passed version active and save the choice; 404 unknown, 409 not passed."""
        version = next((v for v in self.versions() if v.id == version_id), None)
        if version is None:
            raise ApiError(404, f"Unknown model version '{version_id}'.", field="version")
        if version.status != "passed":
            raise ApiError(409, "Only a version that passed the checks can be made active.", field="version")
        self.get(version_id)  # make sure it loads before switching
        row = db.scalar(select(Setting).where(Setting.key == "active_model", Setting.user_id.is_(None)))
        if row is None:
            db.add(Setting(key="active_model", user_id=None, value=version_id))
        else:
            row.value = version_id
        db.commit()
