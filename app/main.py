from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import init_db
from app.routers import api, author, reader
from app.templating import STATIC_DIR


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(reader.router)
app.include_router(author.public_router)
app.include_router(author.router)
app.include_router(api.router)


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "tables": 8}