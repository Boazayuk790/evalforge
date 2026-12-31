from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.db import Base, engine
from app.routers import auth, calibration, code, evaluations, integrity, quality, rubrics, tasks


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_create_tables:  # dev only; production uses Alembic migrations
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="EvalForge", version="0.5.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(rubrics.router)
app.include_router(tasks.router)
app.include_router(evaluations.router)
app.include_router(calibration.router)
app.include_router(quality.router)
app.include_router(code.router)
app.include_router(integrity.router)


@app.get("/health")
def health():
    return {"status": "ok"}
