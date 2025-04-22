# mcp_server/tool_loader.py

import importlib
from typing import List
from fastapi import APIRouter

TOOL_MODULES = [
    "mcp_server.tools.sales.summary_tool",
    "mcp_server.tools.sales.compare_tool",
]

def load_tool_routers() -> List[APIRouter]:
    """
    Dynamically loads and returns a list of FastAPI routers from registered tool modules.
    """
    routers = []

    for module_path in TOOL_MODULES:
        try:
            module = importlib.import_module(module_path)
            if hasattr(module, "router"):
                routers.append(module.router)
                print(f"✅ Loaded router from {module_path}")
            else:
                print(f"⚠️ No router found in {module_path}, skipping...")
        except Exception as e:
            print(f"❌ Failed to load {module_path}: {e}")

    return routers