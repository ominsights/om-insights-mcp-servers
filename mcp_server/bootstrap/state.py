"""Process-local runtime state for FastMCP bootstrap.

FastMCP owns the ASGI lifespan, so the few process-level handles are kept here
instead of being scattered across the entrypoint.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RuntimeState:
	mcp_instance: Any = None
	db_client: Any = None
	db: Any = None
	business_db: Any = None
	container: Any = None
	config: dict = field(default_factory=dict)
	settings: Any = None
	redis_client: Any = None
	embedding_provider: Any = None
	llm_client: Any = None
	tool_catalog: Any = None
	tool_executor: Any = None


runtime_state = RuntimeState()
