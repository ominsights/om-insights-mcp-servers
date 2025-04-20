# mcp_server/app.py

import asyncio
from typing import AsyncIterator
from fastapi import FastAPI, Request, APIRouter
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi_mcp import FastApiMCP

app = FastAPI(
    title="Test MCP Server",
    description="Test server for validating FastApiMCP integration with OpenAPI schema.",
    version="0.1.0",
    openapi_url="/openapi.json",  # Optional: aligns with default
    docs_url="/docs",             # Optional: aligns with default
    redoc_url="/redoc",           # Optional: aligns with default
)
router = APIRouter()

# Create MCP instance
mcp = FastApiMCP(
    app,
    name="My MCP Server",
    base_url="http://localhost:8888",
    describe_all_responses=True,
    describe_full_response_schema=True,
    include_tags=["tools"]
)

# Tool 1: Echo
@router.post("/echo", tags=["tools"], operation_id="echo")
async def echo(request: Request) -> JSONResponse:
    data = await request.json()
    return JSONResponse({"echo": data.get("message", "")})

# Tool 2: Simple stream
async def count_stream(n: int) -> AsyncIterator[str]:
    for i in range(n):
        yield f"data: {i}\n\n"
        await asyncio.sleep(0.2)

@router.post("/count", tags=["tools"], operation_id="count")
async def count(request: Request):
    data = await request.json()
    return StreamingResponse(count_stream(data.get("count", 5)), media_type="text/event-stream")

# Health check
@app.get("/health")
async def health(): return {"status": "ok"}


@app.post("/ping", tags=["tools"])
async def ping():
    return {"pong": "pong!"}
# Register routes
app.include_router(router)
mcp.mount(router)
print("🔥 Registered MCP Tools:")
print(mcp.tools)
@app.on_event("startup")
async def dump_registered_tools():
    print("🔥 Registered MCP Tools:")
    print(mcp.tools)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("mcp_server.app:app", host="0.0.0.0", port=8888, reload=True)