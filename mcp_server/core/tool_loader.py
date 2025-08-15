import importlib

from fastapi import FastAPI

from mcp_server.core.tool_registry import TOOL_TAGS


def load_tool_routers(app: FastAPI) -> FastAPI:
    """
    Dynamically loads routers for all tools defined in TOOL_TAGS.
    """

    for category, config in TOOL_TAGS.items():
        for tool in config.get("tools", []):
            module_path = f"mcp_server.tools.{category}.{tool['file_name']}"
            try:
                module = importlib.import_module(module_path)
                if hasattr(module, "router"):
                    app.include_router(module.router)
                    # app.include_router(module.router, tags=[category])
                    # router_tags = tool.get("tags", [category])
                    # app.include_router(module.router, tags=router_tags)

                    print(f"✅ Loaded router from {module_path}")
                else:
                    print(f"⚠️ No router found in {module_path}, skipping...")
            except Exception as e:
                print(f"❌ Failed to load {module_path}: {e}")

    return app