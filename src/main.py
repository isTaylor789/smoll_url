import asyncio

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from contextlib import asynccontextmanager

from src.conf.routes import register_routers
from src.conf.container import container
from src.conf.db import Base
from src.middlewares.error_handler_middleware import (
    http_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from src.middlewares.rate_limit_middleware import RateLimitMiddleware

# forzar carga de entities (url model cargado via container.py)
# import src.entities  # legacy — removido, el modelo Url se carga en container.py


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 🔌 Probar conexión
    async with container.engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
        print("✅ DB OK")

    # 🧱 Crear tablas
    async with container.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield


app = FastAPI(
    title="smool_url",
    lifespan=lifespan,
)

# ── Exception handlers ──────────────────────────────────────────────────────
app.add_exception_handler(HTTPException,          http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception,              generic_exception_handler)

app.add_middleware(
    RateLimitMiddleware,
    rate_limiter=container.ip_rate_limiter,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"message": "Hola, FastAPI está vivo 🚀"}


@app.get("/health")
async def health(db: AsyncSession = Depends(container.db_session)):
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}

# routes
register_routers(app)
