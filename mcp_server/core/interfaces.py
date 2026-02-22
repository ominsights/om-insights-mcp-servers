# mcp_server/core/interfaces.py
"""
Core Protocol Interfaces for MCP Server Tool Execution.

These define contracts for the TOOL EXECUTION pipeline:
- Executors (template, native, composite, external)
- Resolvers (input enrichment - document_id → content)
- LLM client (abstraction for LLM providers)

Architecture:
┌─────────────────────────────────────────────────────────────────────┐
│  core/interfaces.py (THIS FILE)                                     │
│  Tool execution contracts - used by executors and DI container      │
│  ├── ToolExecutorProtocol (base for all executors)                  │
│  ├── TemplateExecutorProtocol (LLM prompt execution)                │
│  ├── NativeExecutorProtocol (Python handler execution)              │
│  ├── InputResolverProtocol (input enrichment)                       │
│  └── LLMClientProtocol (LLM invocation)                             │
└─────────────────────────────────────────────────────────────────────┘

Design Principles:
1. LEAN - Only essential enrichment (document resolution)
2. MODULAR - Each component has single responsibility
3. DI-READY - All dependencies injectable via protocols
4. TESTABLE - Mock any component via protocol

Note: Executors use Dict[str, Any] for context (not a typed model).
This keeps the interface simple and avoids unnecessary abstraction.
"""

from typing import Protocol, Dict, Any, Optional, List, runtime_checkable


# ═══════════════════════════════════════════════════════════════════════════
# EXECUTOR PROTOCOLS
# ═══════════════════════════════════════════════════════════════════════════

@runtime_checkable
class ToolExecutorProtocol(Protocol):
	"""
	Base protocol for all tool executors.
	
	Implementations:
	- TemplateExecutor: LLM prompt execution
	- NativeExecutor: Python handler execution
	- CompositeExecutor: Tool chain execution
	- ExternalExecutor: External API execution
	"""
	
	async def execute(self, tool: Any,  # Tool model
					  context: Dict[str, Any], input_data: Dict[str, Any]) -> Any:  # ExecutionResult
		"""
		Execute a tool.
		
		Args:
			tool: Tool definition from MongoDB
			context: Execution context (business_id, user_id)
			input_data: Input parameters from user
		
		Returns:
			ExecutionResult with success/error and data
		"""
		...


@runtime_checkable
class TemplateExecutorProtocol(ToolExecutorProtocol, Protocol):
	"""
	Protocol for TEMPLATE tool execution.
	
	TEMPLATE tools are our scaling superpower:
	- Add new tools by inserting MongoDB documents
	- No code deploy needed
	- Instant tool creation
	
	Pipeline:
	1. Resolve inputs (document_id → content)
	2. Fill prompt template
	3. Call LLM
	4. Parse output
	5. Return result
	"""
	
	async def execute(self, tool: Any, context: Dict[str, Any], input_data: Dict[str, Any]) -> Any:
		"""Execute a template tool."""
		...
	
	def fill_template(self, template: str, input_data: Dict[str, Any]) -> str:
		"""Fill template placeholders with input data."""
		...


@runtime_checkable
class NativeExecutorProtocol(ToolExecutorProtocol, Protocol):
	"""
	Protocol for NATIVE tool execution.
	
	NATIVE tools are Python handlers for complex logic:
	- Vector search
	- Multi-step processing
	- Custom algorithms
	"""
	
	async def execute(self, tool: Any, context: Dict[str, Any], input_data: Dict[str, Any]) -> Any:
		"""Execute a native tool."""
		...


# ═══════════════════════════════════════════════════════════════════════════
# NATIVE TOOL HANDLER PROTOCOLS
# ═══════════════════════════════════════════════════════════════════════════

@runtime_checkable
class NativeToolProtocol(Protocol):
	"""
	Protocol for native tool handlers.
	
	Native tools encode domain expertise as Python code.
	They receive enriched input (resolvers already ran) and return results.
	
	Example implementations:
	- DocumentSearchHandler (vector search)
	- ClauseFinderHandler (legal domain)
	- GSTCalculatorHandler (CA domain)
	"""
	
	@property
	def slug(self) -> str:
		"""Handler identifier (matches tool.implementation.handler)."""
		...
	
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Execute the tool logic.
		
		Args:
			context: Execution context (business_id, user_id)
			input_data: ENRICHED input (resolvers already ran)
		
		Returns:
			Tool output data (will be wrapped in ExecutionResult)
		"""
		...


@runtime_checkable
class HandlerRegistryProtocol(Protocol):
	"""
	Registry for native tool handlers.
	
	Mirrors ResolverRegistry pattern for plug-and-play handlers.
	"""
	
	def register(self, handler: NativeToolProtocol) -> None:
		"""Register a handler."""
		...
	
	def get(self, slug: str) -> Optional[NativeToolProtocol]:
		"""Get handler by slug."""
		...
	
	def list_handlers(self) -> List[str]:
		"""List registered handler slugs."""
		...


# ═══════════════════════════════════════════════════════════════════════════
# INPUT RESOLVER PROTOCOLS
# ═══════════════════════════════════════════════════════════════════════════

@runtime_checkable
class InputResolverProtocol(Protocol):
	"""
	Protocol for input resolution/enrichment.
	
	Resolvers transform input references into actual content:
	- document_id → document_text
	- user_id → user_profile (future)
	
	Design: LEAN - only resolve what's ESSENTIAL and MISSING.
	Context Engine handles conversation context.
	"""
	
	@property
	def resolver_type(self) -> str:
		"""Type identifier for this resolver (e.g., 'document')."""
		...
	
	@property
	def input_field(self) -> str:
		"""Input field this resolver handles (e.g., 'document_id')."""
		...
	
	@property
	def output_field(self) -> str:
		"""Output field this resolver produces (e.g., 'document_text')."""
		...
	
	def can_resolve(self, input_data: Dict[str, Any]) -> bool:
		"""
		Check if this resolver can handle the input.
		
		Args:
			input_data: Input parameters
		
		Returns:
			True if input_field is present and output_field is missing
		"""
		...
	
	async def resolve(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Resolve input and return enriched data.
		
		Args:
			input_data: Original input parameters
			context: Execution context (business_id, user_id)
		
		Returns:
			Enriched input data with resolved content
		"""
		...


@runtime_checkable
class ResolverRegistryProtocol(Protocol):
	"""
	Registry for input resolvers.
	
	Allows extensible input resolution:
	- Register new resolvers at runtime
	- Chain multiple resolvers
	- Skip resolvers that don't apply
	"""
	
	def register(self, resolver: InputResolverProtocol) -> None:
		"""Register a resolver."""
		...
	
	def get_applicable_resolvers(self, input_data: Dict[str, Any]) -> List[InputResolverProtocol]:
		"""Get resolvers that can handle this input."""
		...
	
	async def resolve_all(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Apply all applicable resolvers to enrich input.
		
		Args:
			input_data: Original input parameters
			context: Execution context
		
		Returns:
			Fully enriched input data
		"""
		...


# ═══════════════════════════════════════════════════════════════════════════
# LLM CLIENT PROTOCOL
# ═══════════════════════════════════════════════════════════════════════════

@runtime_checkable
class LLMClientProtocol(Protocol):
	"""
	Protocol for LLM invocation.
	
	Abstracts LLM provider (Bedrock, OpenAI, etc.)
	"""
	
	async def invoke(self, prompt: str, *, system_prompt: Optional[str] = None, model: str, max_tokens: int,
					 temperature: float) -> tuple[str, int]:
		"""
		Invoke LLM and return response.
		
		Args:
			prompt: User prompt
			system_prompt: Optional system prompt
			model: Model identifier
			max_tokens: Max output tokens
			temperature: Sampling temperature
		
		Returns:
			Tuple of (response_text, tokens_used)
		"""
		...