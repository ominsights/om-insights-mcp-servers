"""
Base Tool Infrastructure
========================

Provides base classes and utilities for creating MCP tools.
All tools inherit from BaseTool for consistent structure.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Type, List
from pydantic import BaseModel


class BaseTool(ABC):
    """
    Base class for all MCP tools.
    
    Each tool must define:
    - name: Tool identifier
    - description: What the tool does
    - input_model: Pydantic model for input validation
    - output_model: Pydantic model for output
    - execute(): The actual tool logic
    """
    
    name: str = ""
    description: str = ""
    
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


# Global tool registry
_tool_registry: Dict[str, BaseTool] = {}


def register_tool(tool_class: Type[BaseTool]) -> Type[BaseTool]:
    """Decorator to register a tool class"""
    instance = tool_class()
    _tool_registry[instance.name] = instance
    return tool_class


def get_all_tools() -> Dict[str, BaseTool]:
    """Get all registered tools"""
    return _tool_registry


def get_tool(name: str) -> Optional[BaseTool]:
    """Get a specific tool by name"""
    return _tool_registry.get(name)
