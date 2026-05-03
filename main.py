"""
J Lalrinmawia Dream Land — Production FastAPI Backend
Author: AI Engineer
Version: 2.0.0
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import time

from core.config import settings
from core.database import connect_db, close_db
from routes import reservations, menu, auth, ai_chat, payments, admin

# ── Logging ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("dreamland")


# ── Lifespan (startup / shutdown) ────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🏨 Dream Land API starting up…")
    await connect_db()
    yield
    logger.info("🏨 Dream Land API shutting down…")
    await close_db()


# ── App Factory ──────────────────────────────────────────────────
app = FastAPI(
    title="J Lalrinmawia Dream Land API",
    description="Production-ready backend for a 5-star luxury hotel & restaurant.",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# ── Middleware ────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)


@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    response.headers["X-Process-Time"] = str(round(time.time() - start, 4))
    return response


# ── Global Exception Handler ─────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"success": False, "message": "Internal server error. Please try again."},
    )


# ── Routes ───────────────────────────────────────────────────────
app.include_router(auth.router,         prefix="/api/auth",         tags=["Auth"])
app.include_router(menu.router,         prefix="/api/menu",         tags=["Menu"])
app.include_router(reservations.router, prefix="/api/reservations", tags=["Reservations"])
app.include_router(ai_chat.router,      prefix="/api/ai",           tags=["AI Assistant"])
app.include_router(payments.router,     prefix="/api/payments",     tags=["Payments"])
app.include_router(admin.router,        prefix="/api/admin",        tags=["Admin"])


# ── Health Check ─────────────────────────────────────────────────
@app.get("/api/health", tags=["Health"])
async def health():
    return {"status": "✅ OK", "service": "Dream Land API", "version": "2.0.0"}


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "🏨 Welcome to J Lalrinmawia Dream Land API",
        "docs": "/api/docs",
        "version": "2.0.0",
    }
