"""
Base Tool Infrastructure
========================

Provides the BaseTool class that all tools must inherit from.
Tools self-register when their module is imported.

How to create a new tool:
1. Create a file in the appropriate layer folder
2. Define input/output Pydantic models
3. Create a class inheriting from BaseTool
4. Decorate with @register_tool
5. Register metadata with register_tool_metadata()

Example:
    from mcp_server.tools.base import BaseTool, register_tool
    from mcp_server.tools.registry import register_tool_metadata, ToolLayer
    
    class MyInput(BaseModel):
        business_id: str = Field(description="Business ID")
        query: str = Field(description="Search query")
    
    class MyOutput(BaseModel):
        results: List[str]
    
    @register_tool
    class MyTool(BaseTool):
        name = "my_tool"
        description = "Does something useful"
        
        @property
        def input_model(self):
            return MyInput
        
        @property
        def output_model(self):
            return MyOutput
        
        async def execute(self, business_id: str, query: str) -> MyOutput:
            # Tool logic here
            return MyOutput(results=["result1", "result2"])
    
    # Register metadata for layer tracking
    register_tool_metadata(
        name="my_tool",
        description="Does something useful",
        layer=ToolLayer.UNIVERSAL,
        layer_path="universal",
        module_path="mcp_server.tools.universal.my_tool",
        tags=["search"]
    )
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Type, List
from pydantic import BaseModel


class BaseTool(ABC):
    """
    Base class for all MCP tools.
    
    Each tool must define:
    - name: Tool identifier (used for registration and access control)
    - description: What the tool does (shown to LLM)
    - input_model: Pydantic model for input validation
    - output_model: Pydantic model for output
    - execute(): The actual tool logic
    """

    name: str = ""
    description: str = ""

    # Whether this tool requires business_id for access control
    requires_business_id: bool = True

    @property
    @abstractmethod
    def input_model(self) -> Type[BaseModel]:
        """Pydantic model for input validation"""
        pass

    @property
    @abstractmethod
    def output_model(self) -> Type[BaseModel]:
        """Pydantic model for output"""
        pass

    @abstractmethod
    async def execute(self, **kwargs) -> BaseModel:
        """Execute the tool logic"""
        pass


# =============================================================================
# TOOL REGISTRY
# =============================================================================

# Global tool registry - stores BaseTool instances by name
_tool_registry: Dict[str, BaseTool] = {}


def register_tool(tool_class: Type[BaseTool]) -> Type[BaseTool]:
    """
    Decorator to register a tool class.
    
    Usage:
        @register_tool
        class MyTool(BaseTool):
            name = "my_tool"
            ...
    """
    instance = tool_class()
    if not instance.name:
        raise ValueError(f"Tool class {tool_class.__name__} must define 'name'")
    _tool_registry[instance.name] = instance
    return tool_class


def get_all_tools() -> Dict[str, BaseTool]:
    """Get all registered tools"""
    return _tool_registry


def get_tool(name: str) -> Optional[BaseTool]:
    """Get a specific tool by name"""
    return _tool_registry.get(name)


def get_tool_names() -> List[str]:
    """Get list of all registered tool names"""
    return list(_tool_registry.keys())


# Legacy function for backward compatibility
def register_tools_with_mcp(mcp) -> int:
    """
    DEPRECATED: Use mcp_wrappers.register_all_mcp_tools() instead.
    """
    from mcp_server.tools.mcp_wrappers import register_all_mcp_tools
    return register_all_mcp_tools(mcp)
