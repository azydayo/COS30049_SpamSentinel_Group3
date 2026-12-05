"""Application factory: wires settings, database, CORS, errors and routers."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import check_schema, init_db
from .errors import ApiError, install_error_handlers
from .routers import auth, batches, calibration, health, llm, metrics, model, predictions, samples, settings as settings_router
from .services.batches import purge_expired
from .services.demo import ensure_demo_batch, seed_demo_user
from .services.llm import LlmService
from .services.registry import ModelStore
from . import tables  # noqa: F401  (registers the ORM tables before init_db)


def create_app(settings: Settings | None = None, engine_kwargs: dict | None = None) -> FastAPI:
    """Build the FastAPI app; engine_kwargs lets tests pass StaticPool for in-memory SQLite."""
    settings = settings or get_settings()
    app = FastAPI(title="SpamSentinel")
    app.state.settings = settings
    kwargs = dict(engine_kwargs or {})
    if settings.database_url.startswith("sqlite") and "connect_args" not in kwargs:
        kwargs["connect_args"] = {"check_same_thread": False}
    app.state.engine = create_engine(settings.database_url, **kwargs)
    check_schema(app.state.engine)  # before create_all, so an old database is reported rather than half-upgraded
    init_db(app.state.engine)
    with Session(app.state.engine) as db:
        purge_expired(db)  # retention holds even when no model loads (ensure_demo_batch is then skipped)
        seed_demo_user(db, settings)
        # Warm the model at startup; a missing or broken file must not stop the app from starting.
        app.state.models = ModelStore(settings)
        try:
            app.state.models.active(db)
            ensure_demo_batch(db, app.state.models, settings)
        except ApiError:
            pass
    # The optional LLM: never blocks start-up; with no GPU or packages it just reports why it is unavailable.
    app.state.llm = LlmService(settings.llm_enabled, settings.llm_adapter_dir)
    if settings.llm_preload:
        app.state.llm.start_background()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(model.router)
    app.include_router(predictions.router)
    app.include_router(samples.router)
    app.include_router(batches.router)
    app.include_router(calibration.router)
    app.include_router(settings_router.router)
    app.include_router(metrics.router)
    app.include_router(llm.router)
    return app


# Module-level app for `uvicorn app.main:app`.
app = create_app()
