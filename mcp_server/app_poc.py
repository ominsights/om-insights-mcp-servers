from fastapi import FastAPI, APIRouter
from pydantic import BaseModel
from fastapi_mcp import FastApiMCP

app = FastAPI(title="Omni Insights API", version="1.0.0")

router = APIRouter()

class EchoInput(BaseModel):
    message: str

class EchoOutput(BaseModel):
    message: str

@router.post("/echo", tags=["tools"], operation_id="echo", response_model=EchoOutput)
async def echo(data: EchoInput):
    print(f"✅ MCP Tool [echo] called with: {data.message}")
    return EchoOutput(message=data.message)

app.include_router(router)

mcp = FastApiMCP(
    app,
    include_tags=["tools"],
    description="MCP server for the Item API",
    describe_all_responses=True,
    describe_full_response_schema=True,
)

# Mount the MCP server directly to your FastAPI app
mcp.mount(router)
print("🔥 Registered MCP Tools:")
print(mcp.tools)
print(mcp.tools)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("mcp_server.app_poc:app", host="0.0.0.0", port=8000, reload=True)