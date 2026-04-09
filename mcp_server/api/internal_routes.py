"""Internal API routes for service-to-service communication."""
from starlette.requests import Request
from starlette.responses import JSONResponse

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.internal")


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
