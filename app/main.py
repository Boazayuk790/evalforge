from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.db import Base, engine
from app.observability import request_context, setup_logging
from app.routers import (
    auth, calibration, code, evaluations, integrity, observability, quality, rubrics, tasks,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_create_tables:  # dev only; production uses Alembic migrations
        Base.metadata.create_all(engine)
    if settings.seed_demo:
        try:
            from app.seed import seed_if_empty

            seed_if_empty()
        except Exception:  # a failed demo seed must never stop the API from starting
            import logging

            logging.getLogger("evalforge").exception("Demo seeding failed")
    yield


setup_logging()
app = FastAPI(title="EvalForge", version="0.6.0", lifespan=lifespan)
app.middleware("http")(request_context)
app.include_router(auth.router)
app.include_router(rubrics.router)
app.include_router(tasks.router)
app.include_router(evaluations.router)
app.include_router(calibration.router)
app.include_router(quality.router)
app.include_router(code.router)
app.include_router(integrity.router)
app.include_router(observability.router)


@app.get("/health")
def health():
    return {"status": "ok"}
