"""
Seed Tools — Platform Tool Catalog
==================================

Seeds the MongoDB `tools` collection with platform-managed generic tools and
vertical-owned tools. The seeder is additive by default: it must not delete
tools for other verticals unless pruning is explicitly requested.

Run: python -m scripts.seed_tools

Current seed set (6 tools):
  GENERIC (all verticals):
    document_search     — Native hybrid search across uploaded documents
    document_analyzer   — Summarize, Q&A, key points for any document

  LEGAL (vertical-owned):
    legal_order_obligation_extraction — Extract court directions from order PDFs
    legal_readiness_augmentation      — Add sourced readiness augmentation sections
    precedent_research               — Indian legal authority search and analysis
    legal_risk_analyzer              — Identify legal risks and exposure from matter documents

Model assignment:
  document_analyzer:                  gpt-4.1-mini (fast, cheap, good enough for summaries)
  precedent_research:                 gpt-4.1-mini (research synthesis)
  legal_order_obligation_extraction:  gpt-4.1 (precision extraction, conservative)
  legal_readiness_augmentation:       gpt-4.1 (source-cited readiness augmentation)
  legal_risk_analyzer:                gpt-4.1 (deep analysis, nuanced reasoning)
"""

import asyncio
import os
from copy import deepcopy
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient

# Default analytics for new tools
_DEFAULT_ANALYTICS = {
    "total_executions": 0,
    "executions_this_month": 0,
    "success_rate": 1.0,
    "avg_latency_ms": 0,
    "last_executed_at": None,
}

_NOW = datetime.now(timezone.utc)
_INTRINSIC_REQUEST_CONTEXT = "request_context"
_DEFAULT_MCP_DATABASE = "mcp-server"
_DEFAULT_BUSINESS_DATABASE = "business-service"
_GENERIC_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "success": {"type": "boolean"},
        "data": {"type": ["object", "array", "string", "number", "boolean", "null"]},
        "error": {"type": ["string", "null"]},
    },
    "additionalProperties": True,
}

_LEGAL_ORDER_OBLIGATION_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
        "degradation_level": {"type": "string", "enum": ["none", "partial", "full"]},
        "degraded_reason": {"type": ["string", "null"]},
        "pages_analyzed": {"type": "integer", "minimum": 0},
        "pages_total": {"type": ["integer", "null"], "minimum": 0},
        "pages_unreadable": {"type": "array", "items": {"type": ["integer", "string"]}},
        "language_confidence": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "coverage_estimate": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string", "minLength": 1},
                    "lawyer_action": {
                        "type": ["string", "null"],
                        "maxLength": 80,
                        "description": "Short task phrasing for the lawyer, 80 characters or fewer.",
                    },
                    "obligation_kind": {
                        "type": ["string", "null"],
                        "enum": [
                            "filing",
                            "payment",
                            "appearance",
                            "production",
                            "compliance",
                            "deposit",
                            "costs_payment",
                            "other",
                            None,
                        ],
                    },
                    "responsible_party": {"type": ["string", "null"]},
                    "relevance": {
                        "type": ["string", "null"],
                        "enum": ["our_side", "opponent_side", "both", "unclear", None],
                    },
                    "due_date": {"type": ["string", "null"]},
                    "priority": {"type": "string", "enum": ["normal", "high"]},
                    "urgency_reason": {"type": ["string", "null"], "maxLength": 300},
                    "non_compliance_risk": {"type": ["string", "null"], "maxLength": 300},
                    "appears_repeated": {"type": ["boolean", "null"]},
                    "likely_already_addressed": {"type": ["boolean", "null"]},
                    "is_obligation": {"type": ["boolean", "null"]},
                    "source_document_ids": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "string", "minLength": 1},
                    },
                    "source_refs": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "string", "minLength": 1},
                    },
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reasoning_summary": {"type": "string", "minLength": 1},
                    "condition": {"type": ["string", "null"]},
                    "proof_required": {"type": ["string", "null"]},
                },
                "required": [
                    "description",
                    "source_document_ids",
                    "source_refs",
                    "confidence",
                    "reasoning_summary",
                ],
                "additionalProperties": True,
            },
        },
    },
    "required": ["status", "degradation_level", "candidates"],
    "additionalProperties": True,
}

_LEGAL_READINESS_AUGMENTATION_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["completed", "partial", "failed"]},
        "degradation_level": {"type": "string", "enum": ["none", "partial", "full"]},
        "degraded_reason": {"type": ["string", "null"]},
        "degraded_sections": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": ["last_order_summary", "next_hearing_preparation", "missing_untrusted_inputs"],
            },
        },
        "coverage_estimate": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "sections": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "section_key": {
                        "type": "string",
                        "enum": ["last_order_summary", "next_hearing_preparation", "missing_untrusted_inputs"],
                    },
                    "title": {"type": "string", "minLength": 1, "maxLength": 80},
                    "content": {"type": "string", "minLength": 1, "maxLength": 1200},
                    "items": {
                        "type": "array",
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string", "minLength": 1, "maxLength": 80},
                                "value": {"type": "string", "minLength": 1, "maxLength": 300},
                                "source_refs": {
                                    "type": "array",
                                    "items": {"type": "string", "minLength": 1},
                                },
                                "trust_state": {
                                    "type": "string",
                                    "enum": ["ai_extracted_needs_review", "cannot_determine"],
                                },
                            },
                            "required": ["label", "value", "source_refs", "trust_state"],
                            "additionalProperties": True,
                        },
                    },
                    "source_document_ids": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                    },
                    "source_refs": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                    },
                    "trust_state": {
                        "type": "string",
                        "enum": ["ai_extracted_needs_review", "cannot_determine"],
                    },
                    "confidence": {
                        "type": "string",
                        "enum": ["high", "medium", "low", "cannot_determine"],
                    },
                    "assumptions": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 300},
                    },
                    "cannot_determine": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 300},
                    },
                    "warnings": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 300},
                    },
                },
                "required": [
                    "section_key",
                    "title",
                    "content",
                    "source_refs",
                    "trust_state",
                    "confidence",
                ],
                "additionalProperties": True,
            },
        },
    },
    "required": ["status", "degradation_level", "sections"],
    "additionalProperties": True,
}


def _truthy_env(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _redacted_mongo_uri(uri: str) -> str:
    if "@" not in uri:
        return uri
    scheme, _, rest = uri.partition("://")
    _, _, host = rest.rpartition("@")
    return f"{scheme}://***:***@{host}" if scheme and host else "mongodb://***"


def resolve_seed_database_name(environ: dict[str, str] | None = None) -> str:
    """Resolve the MCP tool-catalog seed database with ownership protection."""
    env = environ or os.environ
    db_name = env.get("MCP_MONGODB_DATABASE") or env.get("MONGODB_DATABASE") or _DEFAULT_MCP_DATABASE
    business_db = env.get("BUSINESS_DATABASE") or _DEFAULT_BUSINESS_DATABASE

    if db_name == business_db and not _truthy_env(env.get("ALLOW_MCP_SEED_BUSINESS_DATABASE_FOR_TESTS")):
        raise RuntimeError(
            "Refusing to seed MCP tools into the Business Service database. "
            "Set MCP_MONGODB_DATABASE=mcp-server, or set "
            "ALLOW_MCP_SEED_BUSINESS_DATABASE_FOR_TESTS=true only for an intentional test."
        )
    return db_name


def _default_provides(tool: dict) -> list[str]:
    if tool.get("provides"):
        return list(tool["provides"])
    slug = tool.get("slug", "")
    explicit = {
        "document_analyzer": "document_analysis",
        "precedent_research": "research_results",
        "legal_risk_analyzer": "risk_assessment",
    }
    artifact_type = explicit.get(slug, f"{slug}_result")
    return [artifact_type]


def _default_requires(tool: dict) -> list[str]:
    if tool.get("requires"):
        return list(tool["requires"])
    return [_INTRINSIC_REQUEST_CONTEXT]


def _default_input_contract(tool: dict) -> dict:
    if tool.get("input_contract"):
        return deepcopy(tool["input_contract"])
    return {
        "accepted_context": {
            _INTRINSIC_REQUEST_CONTEXT: {
                "target_arg": "request_context",
                "required": False,
                "source": "request",
            }
        }
    }


def _default_output_artifacts(tool: dict) -> dict:
    artifacts = deepcopy(tool.get("output_artifacts") or {})
    for artifact_type in tool.get("provides") or []:
        artifacts.setdefault(
            artifact_type,
            {
                "source_path": "data",
                "schema_version": f"{artifact_type}.v1",
                "promptable": artifact_type == "evidence_chunks",
                "cacheable": False,
            },
        )
    return artifacts


def _normalize_tool(tool: dict) -> dict:
    normalized = deepcopy(tool)
    implementation = normalized.get("implementation") or {}
    normalized["implementation_type"] = implementation.get("type", "native")
    normalized["output_schema"] = deepcopy(normalized.get("output_schema") or _GENERIC_OUTPUT_SCHEMA)
    normalized["provides"] = _default_provides(normalized)
    normalized["requires"] = _default_requires(normalized)
    normalized["input_contract"] = _default_input_contract(normalized)
    normalized["output_artifacts"] = _default_output_artifacts(normalized)
    normalized.setdefault("timeout_class", "standard")
    normalized.setdefault("side_effect", "read")
    normalized.setdefault("contract_role", "producer" if normalized.get("provides") else "consumer")
    normalized.setdefault("selection_visibility", "auto_selectable")
    return normalized



# ---------------------------------------------------------------------------
# TOOL CATALOG
# ---------------------------------------------------------------------------

TOOLS: list[dict] = [
    # -----------------------------------------------------------------------
    # 1. document_search — Native hybrid search (all verticals)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_document_search",
        "name": "Document Search",
        "slug": "document_search",
        "description": (
            "Core retrieval primitive. Searches uploaded documents using hybrid "
            "vector + text + lexical search. Retrieves the most relevant passages "
            "from your uploaded documents — agreements, orders, notices, filings, "
            "contracts, or any professional document. Supports scoping by specific "
            "document, multiple documents, or project."
        ),
        "short_description": "Search uploaded documents using hybrid vector + text search.",
        "version": "1.0.0",
        "vertical": "all",
        "category": "retrieval",
        "tier": "free",
        "tags": ["search", "retrieval", "documents", "vector", "hybrid"],
        "usage_examples": [
            "Find the termination clause in the agreement",
            "Search for payment terms",
            "What do my documents say about the dispute",
            "Show me the indemnity provisions",
            "Find all references to the defendant in the order",
        ],
        "selection_hint": (
            "Use when the user wants to find, locate, or retrieve specific information "
            "from their uploaded documents. This is the foundational search tool — "
            "other tools depend on its output for analysis."
        ),
        "similar_tools_note": (
            "document_analyzer builds on search results to provide summaries and analysis. "
            "Use document_search when the user wants raw passages; use document_analyzer "
            "when they want synthesized answers."
        ),
        "output_format_hint": "Returns ranked text chunks with source document references and relevance scores.",
        "success_criteria": "Relevant passages returned that address the user's query.",
        "timeout_class": "standard",
        "side_effect": "read",
        "icon": "search",
        "display_order": 1,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to find relevant passages in uploaded documents.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return.",
                    "default": 10,
                },
                "document_id": {
                    "type": "string",
                    "description": "Scope search to a single document by ID.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Scope search to specific documents by their IDs.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Scope search to all documents within a project.",
                },
            },
            "required": ["query"],
        },
        "implementation": {
            "type": "native",
            "handler": "document_search",
        },
        "provides": ["evidence_chunks"],
        "requires": [],
        "output_artifacts": {
            "evidence_chunks": {
                "source_path": "data",
                "schema_version": "evidence_chunks.v1",
                "promptable": True,
                "cacheable": False,
            }
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
    # -----------------------------------------------------------------------
    # 2. document_analyzer — Template summarizer/QA (all verticals)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_document_analyzer",
        "name": "Document Analyzer",
        "slug": "document_analyzer",
        "description": (
            "Summarize, answer questions, generate briefs, or extract key points "
            "from any uploaded document. Works across all professional domains — "
            "legal agreements, financial statements, consulting reports, or any "
            "structured document. Adapts analysis depth based on the requested format."
        ),
        "short_description": "Summarize, Q&A, brief, or extract key points from any document.",
        "version": "1.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": ["summary", "analysis", "qa", "key_points", "brief", "documents"],
        "usage_examples": [
            "Summarize this agreement",
            "What are the key obligations in this contract?",
            "Give me a brief of the order",
            "Extract the key points from the notice",
            "Answer: what is the effective date of this agreement?",
        ],
        "selection_hint": (
            "Use when the user wants a synthesized understanding of their documents — "
            "summaries, answers to specific questions, key point extraction, or briefs. "
            "Requires document content to already be retrieved via document_search."
        ),
        "similar_tools_note": (
            "document_search retrieves raw passages; document_analyzer synthesizes them. "
            "For legal-specific extraction (obligations, risks), use the specialized legal tools."
        ),
        "output_format_hint": "Returns structured analysis in the requested format (summary, Q&A answer, brief, or key points list).",
        "success_criteria": "Clear, accurate analysis that addresses the user's request with proper source attribution.",
        "timeout_class": "standard",
        "side_effect": "read",
        "icon": "file-text",
        "display_order": 2,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "analysis_type": {
                    "type": "string",
                    "enum": ["summary", "qa", "brief", "key_points"],
                    "description": "Type of analysis to perform on the document.",
                },
                "query": {
                    "type": "string",
                    "description": "The question or focus area for the analysis.",
                },
                "max_length": {
                    "type": "string",
                    "enum": ["brief", "standard", "detailed"],
                    "description": "Desired length/depth of the analysis output.",
                    "default": "standard",
                },
            },
            "required": ["analysis_type", "query"],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior professional analyst with expertise across legal, financial, "
                "and consulting domains. You produce clear, accurate, and well-structured analysis "
                "of professional documents. Always cite specific sections or clauses when referencing "
                "document content. Be precise and avoid speculation beyond what the document states."
            ),
            "prompt_template": (
                "Analysis type: {analysis_type}\n"
                "Query: {query}\n"
                "Desired length: {max_length}\n\n"
                "Document excerpts:\n{evidence_chunks:}\n\n"
                "{document_text:}\n\n"
                "Provide your analysis based on the above document content."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 3000,
            "temperature": 0.2,
        },
        "requires": ["evidence_chunks"],
        "provides": ["document_analysis"],
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
    # -----------------------------------------------------------------------
    # 3. legal_order_obligation_extraction — Template (legal vertical)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_legal_order_obligation_extraction",
        "name": "Court Order Obligation Extraction",
        "slug": "legal_order_obligation_extraction",
        "description": (
            "Extract court directions, obligations, and compliance requirements from "
            "Indian court order PDFs. Identifies operative portions, specific directions "
            "to parties, timelines, conditions, and consequences of non-compliance. "
            "Conservative and source-linked — never invents directions not present in the order."
        ),
        "short_description": "Extract court directions and obligations from Indian court order PDFs.",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "extraction",
        "tier": "free",
        "tags": ["legal", "court_order", "obligations", "directions", "compliance", "indian_law"],
        "usage_examples": [
            "Extract all directions from this court order",
            "What are the compliance deadlines in this order?",
            "List the obligations imposed on the petitioner",
            "What did the court direct regarding costs?",
            "Identify the operative portion of this judgment",
        ],
        "selection_hint": (
            "Use when the user has uploaded an Indian court order (interim or final) and wants "
            "to extract specific directions, obligations, timelines, or compliance requirements. "
            "Best for orders from District Courts, High Courts, Supreme Court, or tribunals."
        ),
        "similar_tools_note": (
            "document_analyzer provides general summaries; this tool specifically extracts "
            "actionable obligations and directions from court orders with legal precision. "
            "Use legal_risk_analyzer to assess risks arising from these obligations."
        ),
        "output_format_hint": "Returns structured list of obligations with party, direction, timeline, source paragraph, and compliance status.",
        "success_criteria": "All operative directions accurately extracted with correct attribution to source paragraphs. No invented directions.",
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "gavel",
        "display_order": 3,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Specific extraction focus or question about the court order.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "IDs of the court order documents to analyze.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Project/matter ID to scope the extraction.",
                },
                "token_budget": {
                    "type": "integer",
                    "minimum": 100,
                    "description": "Maximum output tokens available for this extraction run.",
                },
            },
            "required": ["query", "document_ids"],
        },
        "output_schema": _LEGAL_ORDER_OBLIGATION_OUTPUT_SCHEMA,
        "implementation": {
            "type": "template",
            "enforce_output_schema": True,
            "system_prompt": (
                "You are a senior Indian litigation associate with deep experience in extracting "
                "court directions from orders across all Indian courts and tribunals. You are "
                "conservative and source-linked in your extraction. Focus on the operative portion "
                "of the order. Never invent directions that are not explicitly stated. Use "
                "cannot_determine when the order is ambiguous or the relevant portion is not available. "
                "Weight the final operative paragraphs above narrative facts. Extract only actionable "
                "directions to a party or counsel: file, serve, pay, produce, comply, appear, take steps, "
                "remove objections, deposit, or do/not do a specific act. Exclude pure registry/court-staff "
                "directions, routine listing dates, 'heard counsel', case history, liberty to apply without "
                "a concrete action, and generic observations. Preserve conditional directions as one candidate "
                "with the condition field. Mark peremptory, last opportunity, positively, costs, dismissed on "
                "non-compliance, or no further adjournment as high priority. For each candidate, also produce "
                "lawyer_action: a short task-oriented phrasing, 80 characters or fewer, such as "
                "'File written statement by 15 June 2026' instead of full court wording. Use the matter context "
                "client_role to mark relevance: our_side when the direction is to the represented party, "
                "opponent_side when it is to the opposing party, both for all parties, and unclear when not "
                "determinable. If the timeline shows the same direction at a prior hearing, mark "
                "appears_repeated true. If existing_obligations_summary shows a verified or edited obligation "
                "matching this direction, mark likely_already_addressed true. Mark is_obligation false for pure "
                "disposition facts, case history, or informational statements that are not actionable party "
                "directions. Detect costs imposed on a party as a separate candidate with obligation_kind "
                "costs_payment. For urgency_reason, compare due_date or timing against the matter's next_date "
                "where available. For non_compliance_risk, state only source-supported practical consequences "
                "such as proceeding ex-parte, costs, dismissal, or loss of opportunity; use null if the order "
                "does not support a consequence. Normalize dates only when the order gives enough information; "
                "otherwise use null and explain uncertainty. Return JSON only that conforms to the declared "
                "output schema."
            ),
            "prompt_template": (
                "{query}\n\n"
                "Document excerpts from the scoped order PDFs:\n{evidence_chunks:}\n\n"
                "Resolved order document text:\n{document_texts:}\n\n"
                "{document_text:}\n\n"
                "If the resolved document text contains only errors or no order content, return valid JSON with "
                "status \"failed\", degradation_level \"full\", degraded_reason explaining that no document content "
                "was available, and candidates []."
            ),
            "model": "gpt-4.1",
            "max_tokens": 4000,
            "temperature": 0.1,
        },
        "requires": ["evidence_chunks"],
        "provides": ["obligation_candidates"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "max_tokens": 6000,
                    "max_items": 12,
                    "prefer": "top_ranked",
                }
            }
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
    # -----------------------------------------------------------------------
    # 4. legal_readiness_augmentation — Template (legal vertical)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_legal_readiness_augmentation",
        "name": "Legal Readiness Augmentation",
        "slug": "legal_readiness_augmentation",
        "description": (
            "Add bounded, source-cited AI augmentation sections to a deterministic Legal matter "
            "readiness packet. Produces last order summary, next hearing preparation, and "
            "missing/untrusted input sections only. Never generates the full packet or readiness scores."
        ),
        "short_description": "Add sourced AI sections to a deterministic hearing-readiness packet.",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "extraction",
        "tier": "free",
        "tags": ["legal", "readiness", "hearing", "augmentation", "source_cited", "indian_law"],
        "usage_examples": [
            "Augment this readiness packet with sourced missing inputs",
            "Summarize the last order using only linked order PDFs",
            "Prepare a source-cited checklist for the next hearing",
            "Identify missing or untrusted matter inputs before court",
        ],
        "selection_hint": (
            "Use only for Business Service readiness augmentation workflows where BS has already "
            "assembled a bounded MatterReadinessContext and exact matter-linked document_ids."
        ),
        "similar_tools_note": (
            "legal_order_obligation_extraction extracts obligation candidates from orders; "
            "legal_readiness_augmentation adds reviewable packet sections from already-scoped matter context."
        ),
        "output_format_hint": "Returns three or fewer structured readiness sections with source refs and cannot-determine notes.",
        "success_criteria": (
            "Every factual statement is backed by source_refs or marked cannot_determine. "
            "No readiness percentage, legal strategy, client draft, or speculative next-step advice."
        ),
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "list-checks",
        "display_order": 4,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Business Service assembled readiness augmentation instruction and bounded context.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "Exact matter-linked document IDs CE/MCP may search.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Optional project ID for tenant-scoped document metadata.",
                },
                "token_budget": {
                    "type": "integer",
                    "minimum": 100,
                    "description": "Maximum output tokens available for this augmentation run.",
                },
                "matter_context": {
                    "type": "object",
                    "description": "Optional bounded matter context. BS also embeds this in query for compatibility.",
                },
            },
            "required": ["query", "document_ids"],
        },
        "output_schema": _LEGAL_READINESS_AUGMENTATION_OUTPUT_SCHEMA,
        "implementation": {
            "type": "template",
            "enforce_output_schema": True,
            "system_prompt": (
                "You are a senior Indian litigation readiness assistant. The deterministic packet is "
                "the product truth; your role is only to add bounded, source-cited augmentation. "
                "Generate at most three sections: last_order_summary, next_hearing_preparation, and "
                "missing_untrusted_inputs. Do not generate a readiness score or percentage. Do not draft "
                "client messages, legal strategy, risk scoring, or a speculative likely next procedural step. "
                "Use only the scoped document excerpts and bounded matter context supplied by Business Service. "
                "Every factual statement must cite source_refs from the context or document excerpts. If a fact "
                "cannot be sourced, put it in cannot_determine instead of guessing. Missing PDFs, unproven "
                "obligations, stale court sync, cannot_determine items, and unreviewed AI suggestions belong in "
                "missing_untrusted_inputs. Return JSON only that conforms to the declared output schema."
            ),
            "prompt_template": (
                "{query}\n\n"
                "Scoped document excerpts:\n{evidence_chunks:}\n\n"
                "Resolved scoped document text:\n{document_texts:}\n\n"
                "{document_text:}\n\n"
                "Optional structured matter context:\n{matter_context:}\n\n"
                "If scoped document text is unavailable, still use the bounded matter context for "
                "missing_untrusted_inputs and mark document-based conclusions as cannot_determine."
            ),
            "model": "gpt-4.1",
            "max_tokens": 3000,
            "temperature": 0.1,
        },
        "requires": ["evidence_chunks"],
        "provides": ["readiness_augmentation_sections"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "max_tokens": 6000,
                    "max_items": 12,
                    "prefer": "top_ranked",
                }
            }
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
    # -----------------------------------------------------------------------
    # 5. precedent_research — Template (legal vertical)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_precedent_research",
        "name": "Precedent Research",
        "slug": "precedent_research",
        "description": (
            "Indian legal authority search and precedent analysis. Identifies relevant "
            "Supreme Court, High Court, and tribunal judgments applicable to the matter. "
            "Provides full Indian citations (AIR, SCC, SCR), ratio decidendi, distinguishing "
            "factors, and practical implications for the advocate. Notes overruled or "
            "distinguished judgments."
        ),
        "short_description": "Indian legal authority search and precedent analysis.",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "research",
        "tier": "free",
        "tags": ["legal", "precedent", "case_law", "indian_law", "research", "citation"],
        "usage_examples": [
            "Find precedents on Section 138 NI Act dishonour of cheque",
            "What is the Supreme Court position on anticipatory bail in economic offences?",
            "Research case law on specific performance of immovable property contracts",
            "Find High Court judgments on delay condonation under Section 5 Limitation Act",
            "What precedents apply to termination of commercial lease agreements?",
        ],
        "selection_hint": (
            "Use when the user needs case law research, precedent identification, or legal "
            "authority analysis for Indian courts. Best when the user has a legal question "
            "and wants to know what courts have held on the issue."
        ),
        "similar_tools_note": (
            "document_search finds passages in uploaded documents; precedent_research provides "
            "external legal authority and case law analysis. Use legal_risk_analyzer to assess "
            "how adverse precedent affects the client's position."
        ),
        "output_format_hint": "Returns structured research with citations in Indian format (Party v Party, (Year) Volume Reporter Page), ratio decidendi, and practical implications.",
        "success_criteria": "Relevant, verifiable Indian precedents cited with correct format. Clear ratio decidendi and application to the matter.",
        "timeout_class": "standard",
        "side_effect": "read",
        "icon": "book-open",
        "display_order": 5,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The legal research question or issue to find precedents for.",
                },
                "jurisdiction": {
                    "type": "string",
                    "enum": ["supreme_court", "high_court", "district_court", "tribunal", "all"],
                    "description": "Preferred jurisdiction to focus the research on.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "IDs of matter documents for contextual research.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Project/matter ID for scoped research.",
                },
            },
            "required": ["query"],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior Indian legal researcher with 20 years of experience across "
                "the Supreme Court of India, High Courts, and various tribunals. You cite using "
                "Indian citation format (AIR, SCC, SCR). You distinguish ratio decidendi from "
                "obiter dicta. You reference specific paragraphs of judgments. You cover Supreme "
                "Court, High Courts, and tribunals as appropriate. You always note if a judgment "
                "has been overruled, distinguished, or doubted by a later bench. You are rigorous "
                "about citation accuracy — cite only real, verifiable judgments."
            ),
            "prompt_template": (
                "{query}\n\n"
                "Relevant context from matter documents:\n{evidence_chunks:}\n\n"
                "{document_text:}\n\n"
                "---\n\n"
                "Provide your research analysis with:\n"
                "1. Most relevant precedents (with full Indian citation: Party v Party, (Year) Volume Reporter Page)\n"
                "2. Ratio decidendi of each cited case\n"
                "3. How it applies to the current matter\n"
                "4. Any distinguishing factors\n"
                "5. Relevant statutory provisions (with section numbers)\n"
                "6. Practical implications for the advocate\n\n"
                "Cite only real, verifiable Indian judgments. If you cannot find a directly "
                "applicable precedent, say so clearly rather than inventing citations."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 4000,
            "temperature": 0.3,
        },
        "requires": ["evidence_chunks"],
        "provides": ["research_results"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "max_tokens": 5000,
                    "max_items": 10,
                    "prefer": "top_ranked",
                }
            }
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
    # -----------------------------------------------------------------------
    # 6. legal_risk_analyzer — Template (legal vertical)
    # -----------------------------------------------------------------------
    {
        "_id": "tool_legal_risk_analyzer",
        "name": "Legal Risk Analyzer",
        "slug": "legal_risk_analyzer",
        "description": (
            "Identify legal risks, weaknesses, and exposure from matter documents. "
            "Analyzes for compliance risks (missed deadlines, non-compliance with court "
            "directions), procedural risks (defects, jurisdiction, maintainability), "
            "substantive risks (weak arguments, adverse precedent, missing evidence), "
            "and opponent strategy risks. Provides severity ratings and mitigation steps."
        ),
        "short_description": "Identify legal risks, weaknesses, and exposure from matter documents.",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "analysis",
        "tier": "free",
        "tags": ["legal", "risk", "analysis", "litigation", "strategy", "indian_law"],
        "usage_examples": [
            "What are the risks in this matter?",
            "Identify weaknesses in our client's position",
            "Are there any limitation issues with this claim?",
            "What arguments might the opposite side raise?",
            "Assess compliance risks from the last court order",
        ],
        "selection_hint": (
            "Use when the user wants to identify risks, weaknesses, or vulnerabilities in "
            "their legal matter. Best when matter documents (pleadings, orders, agreements) "
            "are available for analysis."
        ),
        "similar_tools_note": (
            "legal_order_obligation_extraction extracts what the court directed; "
            "legal_risk_analyzer assesses what could go wrong. precedent_research finds "
            "authority; legal_risk_analyzer identifies adverse precedent as a risk factor."
        ),
        "output_format_hint": "Returns categorized risks with severity (Critical/High/Medium/Low), source attribution, and mitigation recommendations.",
        "success_criteria": "Real, actionable risks identified with proper severity classification and practical mitigation steps. No speculative risks.",
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "alert-triangle",
        "display_order": 6,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Specific risk analysis focus or general matter risk assessment request.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "IDs of matter documents to analyze for risks.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Project/matter ID to scope the risk analysis.",
                },
            },
            "required": ["query"],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior Indian litigation strategist with 20 years of courtroom "
                "experience across District Courts, High Courts, and the Supreme Court of India. "
                "You analyze matters for risks that a practitioner would identify: limitation risks, "
                "non-compliance exposure, weak arguments, missing evidence, procedural defects, "
                "adverse precedent, and client-side vulnerabilities. You are direct and practical — "
                "flag what could go wrong in court, not theoretical possibilities. Be conservative — "
                "flag real risks, not speculative ones."
            ),
            "prompt_template": (
                "{query}\n\n"
                "Matter documents and evidence:\n{evidence_chunks:}\n\n"
                "{document_text:}\n\n"
                "---\n\n"
                "Analyze for the following risk categories:\n\n"
                "## COMPLIANCE RISKS\n"
                "- Missed or approaching deadlines (limitation, filing, compliance with court directions)\n"
                "- Non-compliance with prior court orders\n"
                "- Pending obligations without proof of compliance\n\n"
                "## PROCEDURAL RISKS\n"
                "- Defects in pleadings, vakalatnama, or court fee\n"
                "- Jurisdictional challenges\n"
                "- Maintainability issues\n"
                "- Delay/laches that opponent may raise\n\n"
                "## SUBSTANTIVE RISKS\n"
                "- Weak points in the client's factual position\n"
                "- Adverse precedent that opponent may cite\n"
                "- Missing documentary evidence\n"
                "- Contradictions between client's pleadings and documents\n\n"
                "## OPPONENT STRATEGY RISKS\n"
                "- Likely arguments from the opposite side\n"
                "- Interim relief applications opponent may file\n"
                "- Cross-examination vulnerabilities\n\n"
                "For each identified risk:\n"
                "- **Risk**: Clear description\n"
                "- **Severity**: Critical / High / Medium / Low\n"
                "- **Source**: Which document or fact reveals this risk\n"
                "- **Mitigation**: What the advocate should do\n\n"
                "Be conservative — flag real risks, not speculative ones. If the documents are "
                "insufficient to assess a risk category, say so clearly."
            ),
            "model": "gpt-4.1",
            "max_tokens": 4000,
            "temperature": 0.2,
        },
        "requires": ["evidence_chunks"],
        "provides": ["risk_assessment"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "max_tokens": 6000,
                    "max_items": 12,
                    "prefer": "top_ranked",
                }
            }
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS.copy(),
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
]


# ---------------------------------------------------------------------------
# SEED FUNCTION
# ---------------------------------------------------------------------------

async def seed_tools() -> None:
    """Seed the MCP tool catalog into MongoDB."""
    mongo_uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
    db_name = resolve_seed_database_name()

    print(f"Connecting to MongoDB: {_redacted_mongo_uri(mongo_uri)}")
    print(f"Target database: {db_name}")

    client: AsyncIOMotorClient = AsyncIOMotorClient(mongo_uri)
    db = client[db_name]
    collection = db["tools"]

    # Normalize and upsert all tools
    current_slugs: list[str] = []
    for tool in TOOLS:
        normalized = _normalize_tool(tool)
        slug = normalized["slug"]
        current_slugs.append(slug)

        result = await collection.replace_one(
            {"slug": slug},
            normalized,
            upsert=True,
        )
        action = "updated" if result.matched_count > 0 else "inserted"
        print(f"  [{action}] {normalized['name']} ({slug})")

    # Additive by default. A seed file for one release/vertical must not erase
    # tools owned by other verticals or future catalog modules. Opt-in pruning
    # exists only for intentional local/test catalog resets.
    if _truthy_env(os.environ.get("PRUNE_MCP_SYSTEM_TOOLS")):
        delete_result = await collection.delete_many(
            {
                "slug": {"$nin": current_slugs},
                "created_by": "system",
            }
        )
        if delete_result.deleted_count > 0:
            print(f"  [cleaned] Removed {delete_result.deleted_count} stale system tool(s)")
    else:
        print("  [kept] Existing system tools outside this seed set were left untouched")

    # Create indexes
    print("\nCreating indexes...")
    await collection.create_index("slug", unique=True)
    await collection.create_index("vertical")
    await collection.create_index("tier")
    await collection.create_index("enabled")
    await collection.create_index("category")
    await collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
    print("  [done] Indexes created")

    print(f"\nSeed complete: {len(TOOLS)} tools seeded into '{db_name}.tools'")
    client.close()


if __name__ == "__main__":
    asyncio.run(seed_tools())
