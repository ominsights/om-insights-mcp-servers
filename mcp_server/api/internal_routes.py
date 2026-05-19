"""Internal API routes for service-to-service communication."""
import os

from starlette.requests import Request
from starlette.responses import JSONResponse

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.internal")


def _environment() -> str:
    return str(os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "local").strip().lower()


def _internal_service_api_key() -> str:
    return str(os.getenv("INTERNAL_SERVICE_API_KEY") or os.getenv("MCP_INTERNAL_SERVICE_API_KEY") or "").strip()


def _is_local_environment() -> bool:
    return _environment() in {"", "local", "dev", "development", "test", "testing"}


def _authorize_internal_request(request: Request) -> JSONResponse | None:
    expected = _internal_service_api_key()
    if not expected:
        if _is_local_environment():
            return None
        logger.error("MCP internal route missing INTERNAL_SERVICE_API_KEY in non-local environment")
        return JSONResponse({"success": False, "error": "internal service key is not configured"}, status_code=503)
    supplied = str(
        request.headers.get("x-internal-service-key")
        or request.headers.get("x-api-key")
        or ""
    ).strip()
    if supplied != expected:
        return JSONResponse({"success": False, "error": "unauthorized"}, status_code=401)
    return None


async def ping(request: Request) -> JSONResponse:
    """Shallow health check for ECS/ALB probing. Returns 200 without checking dependencies."""
    return JSONResponse({"status": "ok"})


async def invalidate_tool_catalog_cache(request: Request) -> JSONResponse:
    """Invalidate tool catalog cache. Called by Business Service after tool mutations."""
    unauthorized = _authorize_internal_request(request)
    if unauthorized:
        return unauthorized

    business_id = request.query_params.get("business_id")
    if not business_id:
        return JSONResponse(
            {"success": False, "error": "business_id query parameter is required"},
            status_code=422,
        )

    from mcp_server.bootstrap.runtime_registry import get_tool_catalog

    catalog = get_tool_catalog()
    await catalog.invalidate_catalog_cache()
    logger.info("Tool catalog cache invalidated", business_id=business_id, cache_layers=["memory", "redis"])
    return JSONResponse({"success": True, "message": f"Tool catalog cache invalidated for business {business_id}"})


async def health_check(request: Request) -> JSONResponse:
    """Dependency health check for ECS / ALB health probing."""
    checks = {"status": "healthy", "service": "mcp-server"}
    try:
        db_client = getattr(request.app.state, "ominsights_db_client", None)
        if db_client is None:
            raise RuntimeError("MongoDB client not initialized")
        await db_client.admin.command("ping")
        checks["mongodb"] = "connected"
        checks["tool_catalog"] = "ready" if getattr(
            request.app.state, "ominsights_tool_catalog_ready", False
        ) else "not_ready"
        checks["redis_catalog_cache"] = "enabled" if getattr(
            request.app.state, "ominsights_redis_enabled", False
        ) else "disabled"
    except Exception as exc:
        checks["status"] = "unhealthy"
        checks["mongodb"] = str(exc)
        return JSONResponse(checks, status_code=503)
    return JSONResponse(checks)
