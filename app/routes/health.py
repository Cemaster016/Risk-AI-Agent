"""Health check API endpoint.

Provides a health check endpoint that verifies connectivity to
all Azure service dependencies: AI Search, CosmosDB, and OpenAI.
"""

import logging
import time

from fastapi import APIRouter

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings
from app.models.response_models import HealthResponse, ServiceStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

settings = get_settings()
auth_helper = AzureAuthHelper()

APP_VERSION = "1.0.0"


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Check application health and Azure service connectivity.

    Verifies connectivity to Azure AI Search, CosmosDB, and
    Azure OpenAI. Returns per-service status with latency.

    Returns:
        HealthResponse with overall status and per-service details.
    """
    services = {}

    # Check Azure AI Search
    services["azure_search"] = _check_search()

    # Check Azure CosmosDB
    services["cosmos_db"] = _check_cosmos()

    # Check Azure OpenAI
    services["azure_openai"] = _check_openai()

    # Overall status
    all_healthy = all(s.status == "healthy" for s in services.values())
    overall_status = "healthy" if all_healthy else "degraded"

    return HealthResponse(
        status=overall_status,
        version=APP_VERSION,
        services=services,
    )


def _check_search() -> ServiceStatus:
    """Check Azure AI Search connectivity.

    Returns:
        ServiceStatus with health status and latency.
    """
    try:
        start = time.time()
        search_client = auth_helper.get_search_client()
        # Perform a minimal search to verify connectivity
        results = search_client.search(search_text="", top=1)
        # Consume the iterator to trigger the actual request
        list(results)
        latency = int((time.time() - start) * 1000)
        return ServiceStatus(status="healthy", latency_ms=latency)
    except Exception as e:
        logger.warning("Azure AI Search health check failed: %s", str(e))
        return ServiceStatus(status="unhealthy", latency_ms=None)


def _check_cosmos() -> ServiceStatus:
    """Check Azure CosmosDB connectivity.

    Returns:
        ServiceStatus with health status and latency.
    """
    try:
        start = time.time()
        client = auth_helper.get_cosmos_client()
        # List databases to verify connectivity
        list(client.list_databases())
        latency = int((time.time() - start) * 1000)
        return ServiceStatus(status="healthy", latency_ms=latency)
    except Exception as e:
        logger.warning("CosmosDB health check failed: %s", str(e))
        return ServiceStatus(status="unhealthy", latency_ms=None)


def _check_openai() -> ServiceStatus:
    """Check Azure OpenAI connectivity.

    Returns:
        ServiceStatus with health status and latency.
    """
    try:
        start = time.time()
        openai_client = auth_helper.get_openai_client()
        # Minimal completion to verify connectivity
        openai_client.chat.completions.create(
            model=settings.azure_openai_deployment,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=5,
        )
        latency = int((time.time() - start) * 1000)
        return ServiceStatus(status="healthy", latency_ms=latency)
    except Exception as e:
        logger.warning("Azure OpenAI health check failed: %s", str(e))
        return ServiceStatus(status="unhealthy", latency_ms=None)
