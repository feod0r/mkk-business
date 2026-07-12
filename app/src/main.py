from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.payments import router as payments_router
from src.db import wait_for_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await wait_for_db()
    yield


app = FastAPI(title="Payments Processing Service", lifespan=lifespan)

app.include_router(payments_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
