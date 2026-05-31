from typing import Any


class RecordingLLMClient:
	"""Deterministic LLM fake that records every invocation."""

	def __init__(self, response: str | None = None, *, error: Exception | None = None):
		self.response = response
		self.error = error
		self.calls: list[dict[str, Any]] = []

	async def invoke(
		self,
		prompt: str,
		*,
		system_prompt=None,
		model: str,
		max_tokens: int,
		temperature: float,
		response_format: str | None = None,
	) -> tuple[str, int]:
		self.calls.append(
			{
				"prompt": prompt,
				"system_prompt": system_prompt,
				"model": model,
				"max_tokens": max_tokens,
				"temperature": temperature,
				"response_format": response_format,
			}
		)
		if self.error is not None:
			raise self.error
		if self.response is not None:
			return self.response, max_tokens
		prompt_lower = prompt.lower()
		if "summarize" in prompt_lower:
			response = "This is a mock summary of the document."
		elif "analyze" in prompt_lower:
			response = "Analysis complete with key findings."
		else:
			response = "Mock response for prompt."
		return response, (len(prompt) + len(response)) // 4
