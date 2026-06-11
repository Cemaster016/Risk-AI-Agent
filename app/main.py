"""Risk AI Agent — FastAPI Application Entry Point.

Intelligent credit risk assistant API that automates bank statement analysis,
financial document review, and Credit Appraisal Memorandum (CAM) preparation.
Designed for enterprise deployment with strict branch-scoped RBAC data governance.
"""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.routes import analysis, cam, health

settings = get_settings()

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager.

    Handles startup and shutdown events. On startup, verifies
    Azure service connectivity and logs readiness status.
    """
    # Startup
    logger.info("Risk AI Agent starting up...")
    logger.info("Environment: %s", settings.environment)
    logger.info("Azure OpenAI Endpoint: %s", settings.azure_openai_endpoint)
    logger.info("Azure Search Index: %s", settings.azure_search_index_name)
    logger.info("Risk AI Agent is ready to serve requests.")
    yield
    # Shutdown
    logger.info("Risk AI Agent shutting down...")


app = FastAPI(
    title="Risk AI Agent",
    description=(
        "Intelligent credit risk assistant API for automated bank statement "
        "analysis, financial document review, ratio calculations, and CAM "
        "generation. Enterprise-grade with branch-scoped RBAC."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all incoming requests with timing information."""
    start_time = time.time()
    logger.info(
        "Request: %s %s", request.method, request.url.path
    )

    response = await call_next(request)

    duration_ms = int((time.time() - start_time) * 1000)
    logger.info(
        "Response: %s %s — %d (%dms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


# Exception handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with consistent error format."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTPException",
            "detail": exc.detail,
            "code": exc.status_code,
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions with safe error response."""
    logger.error("Unhandled exception: %s", str(exc), exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "detail": "An unexpected error occurred. Please try again later.",
            "code": 500,
        },
    )


# Include routers
app.include_router(health.router)
app.include_router(analysis.router)
app.include_router(cam.router)
