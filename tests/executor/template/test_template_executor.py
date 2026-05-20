# tests/executor/template/test_template_executor.py
"""
Tests for TemplateExecutor
"""

from typing import Dict, Any

import pytest

from mcp_server.exceptions import TemplateExecutionError
from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.template_tools.prompt_renderer import TemplatePromptRenderer
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.models.tool import Tool


class MockLLMClient:
    """Mock LLM client for testing - returns predictable responses."""

    def __init__(self, response: str | None = None):
        self.response = response
        self.calls: list[dict[str, Any]] = []
    
    async def invoke(
        self,
        prompt: str,
        *,
        system_prompt=None,
        model: str,
        max_tokens: int,
        temperature: float
    ) -> tuple[str, int]:
        """Return mock response based on prompt content."""
        self.calls.append({"prompt": prompt, "model": model, "max_tokens": max_tokens, "temperature": temperature})
        if self.response is not None:
            return self.response, max_tokens
        prompt_lower = prompt.lower()
        
        if "summarize" in prompt_lower:
            response = "This is a mock summary of the document."
        elif "analyze" in prompt_lower:
            response = "Analysis complete with key findings."
        else:
            response = "Mock response for prompt."
        
        # Mock token count
        mock_tokens = (len(prompt) + len(response)) // 4
        return response, mock_tokens


class MockDocumentResolver(InputResolverBase):
    """Mock document resolver for testing."""
    
    def __init__(self, mock_content: str = "This is mock document content."):
        self._mock_content = mock_content
    
    @property
    def resolver_type(self) -> str:
        return "document"
    
    @property
    def input_field(self) -> str:
        return "document_id"
    
    @property
    def output_field(self) -> str:
        return "document_text"
    
    async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
        return self._mock_content


class MockMultiDocumentResolver(InputResolverBase):
    """Mock multi-document resolver for extraction contract tests."""

    @property
    def resolver_type(self) -> str:
        return "multi_document"

    @property
    def input_field(self) -> str:
        return "document_ids"

    @property
    def output_field(self) -> str:
        return "document_texts"

    async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> list[dict[str, str]]:
        assert context["token_budget"] == 800
        return [{"document_id": doc_id, "content": "ORDER: respondent shall file reply in two weeks."} for doc_id in input_value]


def create_test_tool(
    prompt_template: str = "Summarize: {document_text}",
    system_prompt: str = "You are a helpful assistant."
) -> Tool:
    """Create a test tool."""
    return Tool(
        tool_id="test_tool_001",
        name="Test Summarizer",
        slug="test_summarizer",
        description="Test tool for summarization",
        short_description="Test summarizer",
        category="analysis",
        selection_hint=None,
        similar_tools_note=None,
        success_criteria=None,
        input_schema={
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "document_text": {"type": "string"}
            }
        },
        implementation={
            "type": "template",
            "prompt_template": prompt_template,
            "system_prompt": system_prompt,
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 500,
            "temperature": 0.3
        },
        output_schema=None,
        deprecation_message=None,
        business_id=None,
    )


def create_structured_tool() -> Tool:
    tool = create_test_tool(prompt_template="{query}", system_prompt="Return JSON")
    tool.slug = "legal_order_obligation_extraction"
    tool.name = "legal_order_obligation_extraction"
    tool.input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "document_ids": {"type": "array", "items": {"type": "string"}},
            "token_budget": {"type": "integer"},
        },
        "required": ["query"],
    }
    tool.output_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "degradation_level": {"type": "string"},
            "candidates": {"type": "array"},
        },
        "required": ["status", "degradation_level", "candidates"],
    }
    tool.implementation = {
        "type": "template",
        "prompt_template": "{query}\n\n{document_texts:}",
        "system_prompt": "Return JSON",
        "model": "gpt-4.1",
        "max_tokens": 4000,
        "temperature": 0.1,
        "enforce_output_schema": True,
    }
    return tool


def create_readiness_tool() -> Tool:
    tool = create_test_tool(prompt_template="{query}", system_prompt="Return JSON")
    tool.slug = "structured_section_tool"
    tool.name = "structured_section_tool"
    tool.input_schema = {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }
    tool.output_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
            "degradation_level": {"type": "string", "enum": ["none", "partial", "full"]},
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "section_key": {"type": "string", "enum": ["next_hearing_preparation"]},
                        "title": {"type": "string"},
                        "content": {"type": "string", "minLength": 1},
                        "source_refs": {"type": "array", "items": {"type": "string"}},
                        "trust_state": {"type": "string"},
                        "confidence": {"type": "string"},
                    },
                    "required": ["section_key", "title", "content", "source_refs", "trust_state", "confidence"],
                },
            },
        },
        "required": ["status", "degradation_level", "sections"],
    }
    tool.implementation = {
        "type": "template",
        "prompt_template": "{query}",
        "system_prompt": "Return JSON",
        "enforce_output_schema": True,
        "output_normalization": {"legacy_sections_from_schema": True},
    }
    return tool


def create_order_obligation_tool() -> Tool:
    tool = create_structured_tool()
    tool.slug = "structured_candidate_tool"
    tool.name = "structured_candidate_tool"
    tool.output_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
            "degradation_level": {"type": "string"},
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string", "minLength": 1},
                        "lawyer_action": {"type": ["string", "null"], "maxLength": 80},
                        "obligation_kind": {
                            "type": ["string", "null"],
                            "enum": ["filing", "payment", "appearance", "production", "compliance", "deposit", "costs_payment", "other", None],
                        },
                        "responsible_party": {"type": ["string", "null"]},
                        "relevance": {"type": ["string", "null"], "enum": ["our_side", "opponent_side", "both", "unclear", None]},
                        "source_document_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                        "source_refs": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                        "confidence": {"type": "number"},
                        "reasoning_summary": {"type": "string", "minLength": 1},
                    },
                    "required": ["description", "source_document_ids", "source_refs", "confidence", "reasoning_summary"],
                    "additionalProperties": True,
                },
            },
        },
        "required": ["status", "degradation_level", "candidates"],
    }
    tool.implementation["output_normalization"] = {
        "candidate_collection": "candidates",
        "source_document_ids_from_input": ["document_ids", "document_id"],
        "list_fields": ["source_refs", "source_document_ids"],
        "field_aliases": {
            "description": ["direction", "obligation", "lawyer_action"],
            "source_refs": ["source_paragraph", "source_ref", "source"],
            "responsible_party": ["party"],
            "relevance": ["client_role"],
        },
        "default_fields": {
            "confidence": 0.6,
            "reasoning_summary": "Extracted from the scoped source text.",
        },
        "enum_defaults": {"obligation_kind": "other"},
        "enum_keyword_rules": {
            "obligation_kind": [
                {
                    "value": "filing",
                    "terms": ["file", "affidavit", "reply", "written statement"],
                    "source_fields": ["obligation_kind", "description", "direction", "lawyer_action"],
                }
            ]
        },
        "truncate_fields": {"description": 1000, "lawyer_action": 80},
    }
    return tool


@pytest.fixture
def mock_llm_client():
    """Create mock LLM client."""
    return MockLLMClient()


@pytest.fixture
def input_resolver_registry():
    """Create input resolver registry with mock document resolver."""
    registry = InputResolverRegistry()
    registry.register(MockDocumentResolver())
    return registry


@pytest.fixture
def executor(mock_llm_client, input_resolver_registry):
    """Create TemplateExecutor with mocks."""
    return TemplateExecutor(
        llm_client=mock_llm_client,
        input_resolver_registry=input_resolver_registry
    )


@pytest.fixture
def prompt_renderer():
    """Create prompt renderer for template rendering tests."""
    return TemplatePromptRenderer()


class TestTemplateExecutor:
    """Tests for TemplateExecutor."""
    
    @pytest.mark.asyncio
    async def test_execute_with_document_resolution(self, executor):
        """Test execution with document_id resolution."""
        tool = create_test_tool()
        context = {"business_id": "test_business"}
        input_data = {"document_id": "doc_123"}
        
        result = await executor.execute(tool, context, input_data)
        
        assert result.success is True
        assert "response" in result.data
        assert result.tokens_used > 0
        assert "document" in result.resolvers_applied
    
    @pytest.mark.asyncio
    async def test_execute_with_direct_text(self, executor):
        """Test execution with document_text provided directly."""
        tool = create_test_tool()
        context = {"business_id": "test_business"}
        input_data = {"document_text": "Direct document content here."}
        
        result = await executor.execute(tool, context, input_data)
        
        assert result.success is True
        assert "response" in result.data
        # No resolver should be applied since document_text is provided
        assert "document" not in result.resolvers_applied

    @pytest.mark.asyncio
    async def test_execute_with_scoped_document_ids_resolves_document_texts(self):
        registry = InputResolverRegistry()
        registry.register(MockMultiDocumentResolver())
        llm = MockLLMClient(
            response='{"status":"completed","degradation_level":"none","candidates":[]}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=registry)
        tool = create_structured_tool()

        result = await executor.execute(
            tool,
            {"business_id": "biz-1"},
            {"query": "Extract obligations", "document_ids": ["doc-a"], "token_budget": 800},
        )

        assert result.success is True
        assert "multi_document" in result.resolvers_applied
        assert "ORDER: respondent shall file reply" in llm.calls[0]["prompt"]
        assert llm.calls[0]["max_tokens"] == 800
    
    @pytest.mark.asyncio
    async def test_execute_missing_template(self, executor):
        """Test error when prompt_template is missing."""
        tool = create_test_tool()
        tool.implementation = {"type": "template"}  # No prompt_template
        context = {"business_id": "test_business"}
        input_data = {"document_id": "doc_123"}
        
        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(tool, context, input_data)
        
        assert "missing prompt_template" in str(exc_info.value).lower()
    
    @pytest.mark.asyncio
    async def test_prompt_renderer_simple(self, prompt_renderer):
        """Test simple template filling."""
        template = "Query: {query}"
        input_data = {"query": "What is the meaning of life?"}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "Query: What is the meaning of life?"
    
    @pytest.mark.asyncio
    async def test_prompt_renderer_with_default(self, prompt_renderer):
        """Test template filling with default value."""
        template = "Limit: {limit:10}"
        input_data = {}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "Limit: 10"
    
    @pytest.mark.asyncio
    async def test_prompt_renderer_nested(self, prompt_renderer):
        """Test template filling with nested keys."""
        template = "User: {user.name}"
        input_data = {"user": {"name": "John"}}
        
        result = prompt_renderer.render(template, input_data)
        
        assert result == "User: John"
    
    @pytest.mark.asyncio
    async def test_prompt_renderer_list(self, prompt_renderer):
        """Test template filling with list value."""
        template = "Items:\n{items}"
        input_data = {"items": ["apple", "banana", "cherry"]}
        
        result = prompt_renderer.render(template, input_data)
        
        assert "- apple" in result
        assert "- banana" in result
        assert "- cherry" in result

    @pytest.mark.asyncio
    async def test_prompt_renderer_does_not_expand_braces_inside_user_input(self, prompt_renderer):
        """User-provided braces remain literal and are not treated as placeholders."""
        template = "Question: {query}\nContext: {context:missing}"
        input_data = {"query": "Compare {other_variable} with {context}", "other_variable": "SHOULD_NOT_APPEAR"}

        result = prompt_renderer.render(template, input_data)

        assert "Question: Compare {other_variable} with {context}" in result
        assert "Context: missing" in result
        assert "SHOULD_NOT_APPEAR" not in result

    @pytest.mark.asyncio
    async def test_enforced_output_schema_returns_structured_data_and_caps_tokens(self, input_resolver_registry):
        llm = MockLLMClient('{"status":"completed","degradation_level":"none","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            create_structured_tool(),
            {"business_id": "test_business"},
            {"query": "Extract", "token_budget": 1200},
        )

        assert result.success is True
        assert result.data["structured_data"]["status"] == "completed"
        assert llm.calls[-1]["max_tokens"] == 1200

    @pytest.mark.asyncio
    async def test_enforced_output_schema_rejects_invalid_json(self, input_resolver_registry):
        llm = MockLLMClient('Here is JSON: {"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(
                create_structured_tool(),
                {"business_id": "test_business"},
                {"query": "Extract"},
            )

        assert exc_info.value.error_code == "INVALID_JSON_OUTPUT"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_rejects_schema_mismatch(self, input_resolver_registry):
        llm = MockLLMClient('{"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        with pytest.raises(TemplateExecutionError) as exc_info:
            await executor.execute(
                create_structured_tool(),
                {"business_id": "test_business"},
                {"query": "Extract"},
            )

        assert exc_info.value.error_code == "OUTPUT_SCHEMA_VALIDATION_FAILED"

    @pytest.mark.asyncio
    async def test_enforced_output_schema_applies_declared_defaults(self, input_resolver_registry):
        tool = create_structured_tool()
        tool.output_schema["properties"]["degradation_level"]["default"] = "none"
        llm = MockLLMClient('{"status":"completed","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Extract"},
        )

        assert result.success is True
        assert result.data["structured_data"]["degradation_level"] == "none"
        assert '"degradation_level": "none"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_enforced_output_schema_normalizes_status_alias(self, input_resolver_registry):
        tool = create_structured_tool()
        tool.output_schema["properties"]["status"]["enum"] = ["completed", "partial", "failed"]
        llm = MockLLMClient('{"status":"ok","degradation_level":"none","candidates":[]}')
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            tool,
            {"business_id": "test_business"},
            {"query": "Extract"},
        )

        assert result.success is True
        assert result.data["structured_data"]["status"] == "completed"
        assert '"status": "completed"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_readiness_legacy_section_output_is_wrapped_in_schema_envelope(self, input_resolver_registry):
        llm = MockLLMClient(
            '{"next_hearing_preparation":{"required_to_bring":["Original invoices","Board authorization"],'
            '"hearing_date":"2026-07-05","source_refs":["order.pdf page 2"]}}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            create_readiness_tool(),
            {"business_id": "test_business"},
            {"query": "Prepare readiness"},
        )

        structured = result.data["structured_data"]
        assert structured["status"] == "completed"
        assert structured["degradation_level"] == "none"
        assert structured["sections"][0]["section_key"] == "next_hearing_preparation"
        assert structured["sections"][0]["source_refs"] == ["order.pdf page 2"]
        assert "Original invoices" in structured["sections"][0]["content"]
        assert '"sections"' in result.data["response"]

    @pytest.mark.asyncio
    async def test_order_obligation_legacy_candidate_fields_are_normalized(self, input_resolver_registry):
        llm = MockLLMClient(
            '{"status":"ok","degradation_level":"none","candidates":[{'
            '"direction":"Affidavit in reply shall be filed within ten days.",'
            '"lawyer_action":"File affidavit in reply to I.A. No. 2 within 10 days from order date",'
            '"party":"defendant","client_role":"opponent_side","obligation_kind":"file_affidavit",'
            '"source":"Page 2, para 7"}]}'
        )
        executor = TemplateExecutor(llm_client=llm, input_resolver_registry=input_resolver_registry)

        result = await executor.execute(
            create_order_obligation_tool(),
            {"business_id": "test_business"},
            {"query": "Extract obligations", "document_ids": ["order-1"]},
        )

        candidate = result.data["structured_data"]["candidates"][0]
        assert result.data["structured_data"]["status"] == "completed"
        assert candidate["description"] == "Affidavit in reply shall be filed within ten days."
        assert candidate["source_document_ids"] == ["order-1"]
        assert candidate["source_refs"] == ["Page 2, para 7"]
        assert candidate["responsible_party"] == "defendant"
        assert candidate["relevance"] == "opponent_side"
        assert candidate["obligation_kind"] == "filing"
        assert candidate["confidence"] == 0.6
        assert '"description": "Affidavit in reply shall be filed within ten days."' in result.data["response"]


class TestInputResolverRegistry:
    """Tests for InputResolverRegistry."""
    
    @pytest.mark.asyncio
    async def test_resolve_all_applies_resolver(self, input_resolver_registry):
        """Test that resolve_all applies applicable resolvers."""
        input_data = {"document_id": "doc_123"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert "document_text" in result
        assert "document" in applied
    
    @pytest.mark.asyncio
    async def test_resolve_all_skips_when_output_exists(self, input_resolver_registry):
        """Test that resolver is skipped when output field exists."""
        input_data = {"document_id": "doc_123", "document_text": "Already provided"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert result["document_text"] == "Already provided"
        assert "document" not in applied
    
    @pytest.mark.asyncio
    async def test_resolve_all_no_applicable_resolvers(self, input_resolver_registry):
        """Test when no resolvers are applicable."""
        input_data = {"query": "some query"}
        context = {"business_id": "test_business"}
        
        result, applied = await input_resolver_registry.resolve_all(input_data, context)
        
        assert result == input_data
        assert len(applied) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
