"""Internal API routes for service-to-service communication."""
from starlette.requests import Request
from starlette.responses import JSONResponse

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.internal")


async def ping(request: Request) -> JSONResponse:
    """Shallow health check for ECS/ALB probing. Returns 200 without checking dependencies."""
    return JSONResponse({"status": "ok"})


async def invalidate_tool_cache(request: Request) -> JSONResponse:
    """Invalidate tool registry cache. Called by Business Service after tool mutations."""
    business_id = request.query_params.get("business_id")
    if not business_id:
        return JSONResponse(
            {"success": False, "error": "business_id query parameter is required"},
            status_code=422,
        )

    from mcp_server.registry.tool_registry import get_tool_registry

    registry = get_tool_registry()
    registry.invalidate_cache()
    logger.info("Tool cache invalidated", business_id=business_id)
    return JSONResponse({"success": True, "message": f"Cache invalidated for business {business_id}"})


async def health_check(request: Request) -> JSONResponse:
    """Basic health check for ECS / ALB health probing."""
    from mcp_server import app as mcp_app

    checks = {"status": "healthy", "service": "mcp-server"}
    try:
        if mcp_app._db_client is None:
            raise RuntimeError("MongoDB client not initialized")
        await mcp_app._db_client.admin.command("ping")
        checks["mongodb"] = "connected"
    except Exception as exc:
        checks["status"] = "unhealthy"
        checks["mongodb"] = str(exc)
        return JSONResponse(checks, status_code=503)
    return JSONResponse(checks)
