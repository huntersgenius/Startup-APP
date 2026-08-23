from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import InsecureConfiguration, get_settings
from .db import Base, SessionLocal, engine
from .routers import admin, attempts, auth, billing, catalog

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Refuse to boot a real deployment that still carries development
    # defaults. Every item here is an account-takeover or free-credits path,
    # and each is a silent one — nothing about a running server reveals that
    # the JWT secret is the published example.
    problems = settings.unsafe_settings()
    if problems:
        raise InsecureConfiguration(
            "refusing to start with development defaults in environment "
            f"'{settings.environment}':\n  - " + "\n  - ".join(problems)
        )

    # create_all is fine for the MVP; Alembic takes over once the schema has
    # to migrate rather than be created.
    Base.metadata.create_all(bind=engine)
    from .seed import seed

    with SessionLocal() as db:
        counts = seed(db)
    if any(counts.values()):
        logging.getLogger("tayyor").info("seeded: %s", counts)
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Mock-exam readiness platform for Uzbekistan's Milliy sertifikat and DTM "
        "entrance exams. Papers are handed to the client whole so they can be "
        "taken offline and submitted as one idempotent batch."
    ),
)

# The Flutter client talks to this API directly; the origin list is only
# relevant for the admin console and any future web client.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_development else [],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(attempts.router)
app.include_router(billing.router)
app.include_router(admin.router)


@app.get("/health", tags=["ops"])
def health() -> dict:
    return {"status": "ok", "environment": settings.environment}
