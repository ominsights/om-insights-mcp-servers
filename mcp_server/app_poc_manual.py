# mcp_server/app_poc_manual.py

from fastapi import FastAPI, APIRouter, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any

app = FastAPI(title="Omni Insights MCP Server (Manual)", version="1.0.0")

# === Define your actual API tool ===
router = APIRouter()

class EchoInput(BaseModel):
    message: str = Field(..., description="Message to be echoed")

class EchoOutput(BaseModel):
    message: str

@router.post("/echo", tags=["tools"], operation_id="echo", response_model=EchoOutput)
async def echo(data: EchoInput):
    return EchoOutput(message=data.message)

app.include_router(router)

# === MCP Definitions ===

class Tool(BaseModel):
    name: str
    description: str
    inputSchema: dict

@app.get("/mcp", response_model=List[Tool])
async def list_tools():
    return [{
        "name": "echo",
        "description": "Echo a message back",
        "inputSchema": EchoInput.schema()
    }]

class CallToolRequest(BaseModel):
    name: str
    arguments: Dict[str, Any]

class TextContent(BaseModel):
    type: str = "text"
    text: str

class CallToolResult(BaseModel):
    content: List[TextContent]
    isError: bool = False

@app.post("/mcp/messages/", response_model=CallToolResult)
async def call_tool(req: CallToolRequest):
    if req.name == "echo":
        msg = req.arguments.get("message", "")
        return CallToolResult(content=[TextContent(text=msg)])
    return CallToolResult(content=[TextContent(text="Unknown tool")], isError=True)

# === Run ===
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("mcp_server.app_poc_manual:app", host="0.0.0.0", port=8888, reload=True)
