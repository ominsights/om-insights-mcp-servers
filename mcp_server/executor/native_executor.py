"""
Native Executor
===============

Executes NATIVE tools - Python code handlers.

Native tools are for complex logic that can't be done with templates:
- Vector search (document_search)
- Multi-step reasoning
- Complex data transformations
- External API orchestration

How it works:
1. Load handler class from implementation.handler path
2. Instantiate handler
3. Call handler.execute() with input data
4. Return result
"""

import importlib
import logging
from typing import Dict, Any, Optional, Type

from mcp_server.models.tool import Tool
from mcp_server.executor.tool_executor import ExecutionResult

logger = logging.getLogger(__name__)


class BaseNativeTool:
    """
    Base class for native tool implementations.
    
    All native tools must inherit from this and implement execute().
    """
    
    def __init__(self, db: Any = None, **kwargs):
        """
        Initialize the tool.
        
        Args:
            db: Database connection
            **kwargs: Additional dependencies
        """
        self._db = db
        self._kwargs = kwargs
    
    async def execute(
        self,
        user_id: str,
        **input_data
    ) -> Dict[str, Any]:
        """
        Execute the tool logic.
        
        Args:
            user_id: User executing the tool
            **input_data: Tool input parameters
        
        Returns:
            Dict with tool output
        """
        raise NotImplementedError("Native tools must implement execute()")


class NativeExecutor:
    """
    Executes NATIVE tools by loading and calling Python handlers.
    
    Features:
    - Dynamic handler loading from module path
    - Handler caching for performance
    - Dependency injection (db, etc.)
    """
    
    def __init__(
        self,
        db: Any = None,
        handler_cache: Optional[Dict[str, BaseNativeTool]] = None
    ):
        self._db = db
        self._handler_cache = handler_cache or {}
    
    async def execute(
        self,
        tool: Tool,
        user_id: str,
        input_data: Dict[str, Any]
    ) -> ExecutionResult:
        """
        Execute a NATIVE tool.
        
        Args:
            tool: Tool definition
            user_id: User executing the tool
            input_data: Input parameters
        
        Returns:
            ExecutionResult with handler output
        """
        try:
            impl = tool.implementation
            
            # 1. Get handler path
            handler_path = impl.get("handler")
            if not handler_path:
                return ExecutionResult(
                    success=False,
                    error="Native tool missing handler path"
                )
            
            # 2. Load or get cached handler
            handler = await self._get_handler(handler_path)
            if not handler:
                return ExecutionResult(
                    success=False,
                    error=f"Failed to load handler: {handler_path}"
                )
            
            # 3. Execute handler
            result = await handler.execute(user_id=user_id, **input_data)
            
            # 4. Return result
            return ExecutionResult(
                success=True,
                data=result
            )
            
        except Exception as e:
            logger.exception(f"Native execution failed: {tool.slug}")
            return ExecutionResult(
                success=False,
                error=str(e)
            )
    
    async def _get_handler(self, handler_path: str) -> Optional[BaseNativeTool]:
        """
        Get or load a handler.
        
        Args:
            handler_path: Full module path to handler class
                         e.g., "tools.core.document_search.DocumentSearchTool"
        
        Returns:
            Handler instance or None
        """
        # Check cache
        if handler_path in self._handler_cache:
            return self._handler_cache[handler_path]
        
        try:
            # Parse module and class name
            parts = handler_path.rsplit(".", 1)
            if len(parts) != 2:
                logger.error(f"Invalid handler path: {handler_path}")
                return None
            
            module_path, class_name = parts
            
            # Import module
            module = importlib.import_module(module_path)
            
            # Get class
            handler_class: Type[BaseNativeTool] = getattr(module, class_name)
            
            # Instantiate with dependencies
            handler = handler_class(db=self._db)
            
            # Cache
            self._handler_cache[handler_path] = handler
            
            return handler
            
        except ImportError as e:
            logger.error(f"Failed to import handler module: {handler_path} - {e}")
            return None
        except AttributeError as e:
            logger.error(f"Handler class not found: {handler_path} - {e}")
            return None
        except Exception as e:
            logger.exception(f"Failed to load handler: {handler_path}")
            return None
    
    def clear_cache(self):
        """Clear the handler cache."""
        self._handler_cache = {}
    
    def register_handler(self, handler_path: str, handler: BaseNativeTool):
        """
        Manually register a handler (useful for testing).
        
        Args:
            handler_path: Handler path
            handler: Handler instance
        """
        self._handler_cache[handler_path] = handler
