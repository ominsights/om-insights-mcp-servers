from mcp_server.executor.template_executor import TemplateExecutor


def test_template_executor_builds_sources_from_resolved_documents():
	sources=TemplateExecutor._source_refs_from_context(
		{
			"resolved_documents": [
				{"document_id": "doc-1", "filename": "Policy Review.docx"},
				{"document_id": "doc-1", "filename": "Policy Review.docx"},
			]
		},
		"document_analyzer",
	)

	assert sources == [{
		"kind": "document",
		"document_id": "doc-1",
		"filename": "Policy Review.docx",
		"label": "Policy Review.docx",
		"tool": "document_analyzer",
	}]
