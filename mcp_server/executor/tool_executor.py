"""
Tool Executor
=============

Main executor that routes to the correct implementation type.

Usage:
    from mcp_server.executor import get_tool_executor
    
    executor = get_tool_executor()
    result = await executor.execute(
        tool_slug="document_search",
        user_id="user_abc123",
        input_data={"query": "limitation period"}
    )
"""

import logging
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.models.tool import Tool, ToolImplementationType
from mcp_server.models.execution import ToolExecution
from mcp_server.registry.pivot.tool_registry import get_tool_registry

logger = logging.getLogger(__name__)


class ExecutionResult:
    """Result of a tool execution."""
    
    def __init__(
        self,
        success: bool,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        latency_ms: int = 0,
        tokens_used: int = 0
    ):
        self.success = success
        self.data = data or {}
        self.error = error
        self.latency_ms = latency_ms
        self.tokens_used = tokens_used
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        if self.success:
            return {
                "success": True,
                "data": self.data,
                "latency_ms": self.latency_ms
            }
        return {
            "success": False,
            "error": self.error,
            "latency_ms": self.latency_ms
        }


class ToolExecutor:
    """
    Main tool executor that routes to implementation-specific executors.
    
    Responsibilities:
    - Load tool definition from registry
    - Validate user access (tier check)
    - Route to correct executor (native, template, composite, external)
    - Log execution
    - Update analytics
    """
    
    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        native_executor: Optional[Any] = None,
        template_executor: Optional[Any] = None,
        composite_executor: Optional[Any] = None,
        external_executor: Optional[Any] = None
    ):
        self._db = db
        self._native_executor = native_executor
        self._template_executor = template_executor
        self._composite_executor = composite_executor
        self._external_executor = external_executor
    
    def set_native_executor(self, executor):
        """Set the native executor."""
        self._native_executor = executor
    
    def set_template_executor(self, executor):
        """Set the template executor."""
        self._template_executor = executor
    
    def set_composite_executor(self, executor):
        """Set the composite executor."""
        self._composite_executor = executor
    
    def set_external_executor(self, executor):
        """Set the external executor."""
        self._external_executor = executor
    
    async def execute(
        self,
        tool_slug: str,
        user_id: str,
        input_data: Dict[str, Any],
        user_tier: str = "free",
        user_vertical: str = "all",
        query_id: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> ExecutionResult:
        """
        Execute a tool.
        
        Args:
            tool_slug: Tool slug or ID
            user_id: User executing the tool
            input_data: Tool input parameters
            user_tier: User's subscription tier
            user_vertical: User's vertical
            query_id: Optional query ID for linking
            session_id: Optional session ID
        
        Returns:
            ExecutionResult with success/error and data
        """
        start_time = time.time()
        execution_id = f"exec_{uuid.uuid4().hex[:12]}"
        
        try:
            # 1. Get tool from registry
            registry = get_tool_registry()
            tool = await registry.get_tool(tool_slug)
            
            if not tool:
                return ExecutionResult(
                    success=False,
                    error=f"Tool not found: {tool_slug}"
                )
            
            # 2. Check if tool is enabled
            if not tool.enabled:
                return ExecutionResult(
                    success=False,
                    error=f"Tool is disabled: {tool_slug}"
                )
            
            # 3. Check tier access
            if not tool.is_available_for_tier(user_tier):
                return ExecutionResult(
                    success=False,
                    error=f"Tool '{tool.name}' requires {tool.tier} tier. You have {user_tier}."
                )
            
            # 4. Check vertical access
            if not tool.is_available_for_vertical(user_vertical):
                return ExecutionResult(
                    success=False,
                    error=f"Tool '{tool.name}' is not available for {user_vertical} vertical."
                )
            
            # 5. Route to correct executor
            impl_type = tool.implementation_type
            result = await self._route_execution(tool, user_id, input_data)
            
            # 6. Calculate latency
            latency_ms = int((time.time() - start_time) * 1000)
            result.latency_ms = latency_ms
            
            # 7. Log execution
            await self._log_execution(
                execution_id=execution_id,
                tool=tool,
                user_id=user_id,
                input_data=input_data,
                result=result,
                query_id=query_id,
                session_id=session_id
            )
            
            # 8. Update analytics
            await registry.update_tool_analytics(
                tool_id=tool.tool_id,
                success=result.success,
                latency_ms=latency_ms
            )
            
            return result
            
        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            logger.exception(f"Tool execution failed: {tool_slug}")
            
            return ExecutionResult(
                success=False,
                error=str(e),
                latency_ms=latency_ms
            )

    
    async def _route_execution(
        self,
        tool: Tool,
        user_id: str,
        input_data: Dict[str, Any]
    ) -> ExecutionResult:
        """Route execution to the correct executor based on implementation type."""
        impl_type = tool.implementation_type
        
        if impl_type == ToolImplementationType.NATIVE:
            if not self._native_executor:
                return ExecutionResult(
                    success=False,
                    error="Native executor not configured"
                )
            return await self._native_executor.execute(tool, user_id, input_data)
        
        elif impl_type == ToolImplementationType.TEMPLATE:
            if not self._template_executor:
                return ExecutionResult(
                    success=False,
                    error="Template executor not configured"
                )
            return await self._template_executor.execute(tool, user_id, input_data)
        
        elif impl_type == ToolImplementationType.COMPOSITE:
            if not self._composite_executor:
                return ExecutionResult(
                    success=False,
                    error="Composite executor not configured"
                )
            return await self._composite_executor.execute(tool, user_id, input_data)
        
        elif impl_type == ToolImplementationType.EXTERNAL:
            if not self._external_executor:
                return ExecutionResult(
                    success=False,
                    error="External executor not configured"
                )
            return await self._external_executor.execute(tool, user_id, input_data)
        
        else:
            return ExecutionResult(
                success=False,
                error=f"Unknown implementation type: {impl_type}"
            )
    
    async def _log_execution(
        self,
        execution_id: str,
        tool: Tool,
        user_id: str,
        input_data: Dict[str, Any],
        result: ExecutionResult,
        query_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """Log tool execution to MongoDB."""
        try:
            execution = ToolExecution(
                execution_id=execution_id,
                tool_id=tool.tool_id,
                tool_slug=tool.slug,
                user_id=user_id,
                query_id=query_id,
                session_id=session_id,
                input=input_data,
                output_summary=self._summarize_output(result.data) if result.success else None,
                output_size_bytes=len(str(result.data)) if result.data else 0,
                success=result.success,
                error_message=result.error if not result.success else None,
                latency_ms=result.latency_ms,
                tokens_used=result.tokens_used,
                implementation_type=tool.implementation_type.value,
                executed_at=datetime.utcnow()
            )
            
            await self._db["tool_executions"].insert_one(execution.to_mongo_dict())
            
        except Exception as e:
            logger.error(f"Failed to log execution: {e}")
    
    def _summarize_output(self, data: Dict[str, Any], max_length: int = 200) -> str:
        """Create a brief summary of the output."""
        if not data:
            return "No output"
        
        # Try to extract meaningful summary
        if "results" in data:
            count = len(data["results"]) if isinstance(data["results"], list) else 1
            return f"Found {count} results"
        
        if "summary" in data:
            summary = str(data["summary"])
            return summary[:max_length] + "..." if len(summary) > max_length else summary
        
        if "text" in data:
            text = str(data["text"])
            return text[:max_length] + "..." if len(text) > max_length else text
        
        # Generic summary
        keys = list(data.keys())[:3]
        return f"Output with keys: {', '.join(keys)}"


# Singleton instance
_executor_instance: Optional[ToolExecutor] = None


def init_tool_executor(
    db: AsyncIOMotorDatabase,
    native_executor: Optional[Any] = None,
    template_executor: Optional[Any] = None
) -> ToolExecutor:
    """Initialize the global tool executor."""
    global _executor_instance
    _executor_instance = ToolExecutor(
        db=db,
        native_executor=native_executor,
        template_executor=template_executor
    )
    return _executor_instance


def get_tool_executor() -> ToolExecutor:
    """Get the global tool executor instance."""
    if _executor_instance is None:
        raise RuntimeError("Tool executor not initialized. Call init_tool_executor() first.")
    return _executor_instance
