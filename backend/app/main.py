import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin, agent, auth, orders
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging, get_logger
from app.core.spa import resolve_frontend_dist
from app.services.auth_service import ensure_initial_admin
from app.services.embedded_agent import start_embedded_agent, stop_embedded_agent
from app.services.retention_service import purge_documents

settings = get_settings()
configure_logging(
    "DEBUG" if settings.DEBUG else "INFO",
    log_file=settings.LOG_FILE or None,
)
logger = get_logger("printmate.api")

RETENTION_INTERVAL_SECONDS = 15 * 60


async def _retention_loop() -> None:
    while True:
        await asyncio.sleep(RETENTION_INTERVAL_SECONDS)
        db = SessionLocal()
        try:
            purge_documents(db)
        except Exception:
            logger.exception("Periodic document retention purge failed")
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Ensure tables exist when running locally with SQLite; production uses Alembic migrations
    if settings.DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        created_admin = ensure_initial_admin(db)
        if created_admin:
            logger.info(
                "Initial admin user created",
                extra={"extra_data": {"email": created_admin.email}},
            )
        purge_documents(db)
    finally:
        db.close()

    retention_task = asyncio.create_task(_retention_loop())
    embedded_handle = start_embedded_agent()
    try:
        yield
    finally:
        stop_embedded_agent(embedded_handle)
        retention_task.cancel()
        with suppress(asyncio.CancelledError):
            await retention_task


app = FastAPI(
    title="PrintMate API",
    description="Intelligent Printing Automation System API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Tracking-Token", "X-Claim-Token"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "printmate-backend"}


app.include_router(auth.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(agent.router, prefix="/api")

dist = resolve_frontend_dist()
if dist is not None:
    assets_dir = dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        candidate = dist / full_path
        if full_path and candidate.is_file() and dist in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
