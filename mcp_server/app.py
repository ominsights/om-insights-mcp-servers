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
    base_url="http://localhost:8888",
    include_tags=["tools"],
    describe_all_responses=True,
    describe_full_response_schema=True,
)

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