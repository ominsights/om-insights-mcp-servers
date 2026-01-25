"""
Template Executor
=================

Executes TEMPLATE tools - LLM prompt wrappers.

THIS IS OUR SCALING SUPERPOWER!
- Add new tools by inserting MongoDB documents
- No code deploy needed
- Instant tool creation

How it works:
1. Load prompt template from tool definition
2. Fill in placeholders with input data
3. Call LLM (Bedrock)
4. Return response

Example tool definition:
{
    "implementation": {
        "type": "template",
        "prompt_template": "Summarize this document:\n\n{document_text}\n\nSummary:",
        "model": "anthropic.claude-3-haiku-20240307-v1:0",
        "max_tokens": 1000,
        "temperature": 0.3,
        "system_prompt": "You are a helpful assistant."
    }
}
"""

import logging
import re
from typing import Dict, Any, Optional

import boto3
import json

from mcp_server.models.tool import Tool
from mcp_server.executor.tool_executor import ExecutionResult

logger = logging.getLogger(__name__)


class TemplateExecutor:
    """
    Executes TEMPLATE tools using LLM.
    
    Features:
    - Fills prompt templates with input data
    - Supports system prompts
    - Configurable model, temperature, max_tokens
    - Tracks token usage for billing
    """
    
    def __init__(
        self,
        bedrock_client: Optional[Any] = None,
        default_model: str = "anthropic.claude-3-haiku-20240307-v1:0",
        default_max_tokens: int = 1000,
        default_temperature: float = 0.3
    ):
        self._bedrock = bedrock_client or boto3.client(
            "bedrock-runtime",
            region_name="us-east-1"
        )
        self._default_model = default_model
        self._default_max_tokens = default_max_tokens
        self._default_temperature = default_temperature
    
    async def execute(
        self,
        tool: Tool,
        user_id: str,
        input_data: Dict[str, Any]
    ) -> ExecutionResult:
        """
        Execute a TEMPLATE tool.
        
        Args:
            tool: Tool definition
            user_id: User executing the tool
            input_data: Input parameters
        
        Returns:
            ExecutionResult with LLM response
        """
        try:
            impl = tool.implementation
            
            # 1. Get template configuration
            prompt_template = impl.get("prompt_template")
            if not prompt_template:
                return ExecutionResult(
                    success=False,
                    error="Template tool missing prompt_template"
                )
            
            model = impl.get("model", self._default_model)
            max_tokens = impl.get("max_tokens", self._default_max_tokens)
            temperature = impl.get("temperature", self._default_temperature)
            system_prompt = impl.get("system_prompt")
            
            # 2. Fill in template placeholders
            filled_prompt = self._fill_template(prompt_template, input_data)
            
            # 3. Call LLM
            response, tokens_used = await self._call_llm(
                prompt=filled_prompt,
                system_prompt=system_prompt,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            # 4. Return result
            return ExecutionResult(
                success=True,
                data={
                    "response": response,
                    "model": model,
                    "tokens_used": tokens_used
                },
                tokens_used=tokens_used
            )
            
        except Exception as e:
            logger.exception(f"Template execution failed: {tool.slug}")
            return ExecutionResult(
                success=False,
                error=str(e)
            )
    
    def _fill_template(
        self,
        template: str,
        input_data: Dict[str, Any]
    ) -> str:
        """
        Fill template placeholders with input data.
        
        Supports:
        - Simple placeholders: {query}
        - Nested placeholders: {user.name}
        - Default values: {limit:5}
        - List formatting: {items:list}
        """
        result = template
        
        # Find all placeholders
        placeholders = re.findall(r'\{([^}]+)\}', template)
        
        for placeholder in placeholders:
            # Handle default values
            if ':' in placeholder:
                key, default = placeholder.split(':', 1)
                value = input_data.get(key, default)
            else:
                key = placeholder
                value = input_data.get(key, f"[{key}]")
            
            # Handle nested keys
            if '.' in key:
                parts = key.split('.')
                value = input_data
                for part in parts:
                    if isinstance(value, dict):
                        value = value.get(part, f"[{key}]")
                    else:
                        value = f"[{key}]"
                        break
            
            # Format lists
            if isinstance(value, list):
                value = "\n".join(f"- {item}" for item in value)
            
            # Format dicts
            if isinstance(value, dict):
                value = json.dumps(value, indent=2)
            
            # Replace placeholder
            result = result.replace(f"{{{placeholder}}}", str(value))
        
        return result

    
    async def _call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float
    ) -> tuple[str, int]:
        """
        Call the LLM via Bedrock.
        
        Returns:
            Tuple of (response_text, tokens_used)
        """
        # Build messages
        messages = [{"role": "user", "content": prompt}]
        
        # Build request body based on model
        if "claude" in model.lower() or "anthropic" in model.lower():
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": messages
            }
            
            if system_prompt:
                body["system"] = system_prompt
        
        elif "titan" in model.lower():
            body = {
                "inputText": prompt,
                "textGenerationConfig": {
                    "maxTokenCount": max_tokens,
                    "temperature": temperature
                }
            }
        
        else:
            # Generic format
            body = {
                "prompt": prompt,
                "max_tokens": max_tokens,
                "temperature": temperature
            }
        
        # Call Bedrock
        response = self._bedrock.invoke_model(
            modelId=model,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json"
        )
        
        # Parse response
        response_body = json.loads(response["body"].read())
        
        # Extract text based on model
        if "claude" in model.lower() or "anthropic" in model.lower():
            text = response_body.get("content", [{}])[0].get("text", "")
            input_tokens = response_body.get("usage", {}).get("input_tokens", 0)
            output_tokens = response_body.get("usage", {}).get("output_tokens", 0)
            tokens_used = input_tokens + output_tokens
        
        elif "titan" in model.lower():
            results = response_body.get("results", [{}])
            text = results[0].get("outputText", "") if results else ""
            tokens_used = response_body.get("inputTextTokenCount", 0) + \
                         sum(r.get("tokenCount", 0) for r in results)
        
        else:
            text = response_body.get("completion", response_body.get("text", ""))
            tokens_used = response_body.get("usage", {}).get("total_tokens", 0)
        
        return text, tokens_used
    
    def validate_template(self, template: str, input_schema: Dict[str, Any]) -> bool:
        """
        Validate that template placeholders match input schema.
        
        Args:
            template: Prompt template
            input_schema: JSON Schema for input
        
        Returns:
            True if valid
        """
        # Find all placeholders
        placeholders = re.findall(r'\{([^}:]+)', template)
        
        # Get required fields from schema
        properties = input_schema.get("properties", {})
        required = input_schema.get("required", [])
        
        # Check each placeholder
        for placeholder in placeholders:
            # Handle nested keys
            key = placeholder.split('.')[0]
            
            if key not in properties:
                logger.warning(f"Template placeholder '{key}' not in input schema")
        
        return True


class MockTemplateExecutor(TemplateExecutor):
    """
    Mock executor for testing without Bedrock.
    """
    
    def __init__(self):
        super().__init__(bedrock_client=None)
    
    async def _call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float
    ) -> tuple[str, int]:
        """Return mock response."""
        # Generate mock response based on prompt
        if "summarize" in prompt.lower():
            response = "This is a mock summary of the document. Key points include: 1) Main topic, 2) Important details, 3) Conclusions."
        elif "search" in prompt.lower():
            response = "Found relevant information in the documents."
        else:
            response = f"Mock response for prompt: {prompt[:100]}..."
        
        return response, 100  # Mock 100 tokens
