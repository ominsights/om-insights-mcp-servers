"""
Seed Tools — Consolidated Tool Catalog
=======================================

Seeds the MongoDB `tools` collection with the consolidated 8-tool catalog.

Run: python -m scripts.seed_tools

Tool catalog:
  FREE (all verticals):  document_search, document_analyzer, draft_generator
  FREE (all verticals):  contract_analyzer, precedent_research, risk_analyzer
  FREE (all verticals):  tax_advisor, financial_analyzer

Model assignment:
  Knowledge tools (precedent_research, tax_advisor, financial_analyzer): gpt-4.1-mini
  Processing tools (document_analyzer, contract_analyzer, risk_analyzer, draft_generator): gpt-4.1-mini
"""

import asyncio
import os
from copy import deepcopy
from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorClient

# Default analytics for new tools
_DEFAULT_ANALYTICS = {
    "total_executions": 0,
    "executions_this_month": 0,
    "success_rate": 1.0,
    "avg_latency_ms": 0,
    "last_executed_at": None,
}

_NOW = datetime.utcnow()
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


def _truthy_env(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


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
        "contract_analyzer": "contract_analysis",
        "risk_analyzer": "risk_assessment",
        "financial_analyzer": "financial_analysis",
        "draft_generator": "generated_draft",
        "precedent_research": "research_results",
        "tax_advisor": "tax_guidance",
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

# ═══════════════════════════════════════════════════════════════════════════════
# CONSOLIDATED TOOL CATALOG (8 tools)
# ═══════════════════════════════════════════════════════════════════════════════

TOOLS = [
    # ─────────────────────────────────────────────────────────────────────────
    # 1. DOCUMENT SEARCH (free, all) — Native handler, searches MongoDB chunks
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "document_search",
        "name": "Document Search",
        "slug": "document_search",
        "description": (
            "Search across all uploaded documents to find relevant passages, case details, "
            "contract clauses, financial data, or any information. Returns document excerpts "
            "with source filename, page number, and relevance score."
        ),
        "short_description": "Search your documents",
        "version": "2.1.0",
        "vertical": "all",
        "category": "search",
        "tier": "free",
        "tags": [
            "search", "documents", "find", "lookup", "cases", "contracts",
            "clauses", "disputes", "clients", "semantic", "rag",
        ],
        "usage_examples": [
            "Find information about the partnership agreement",
            "Search for the termination clause in my contract",
            "What do my documents say about the payment terms?",
            "Find all mentions of compliance requirements in my files",
            "Search for details about the quarterly review",
        ],
        "selection_hint": (
            "Use for ANY query about the user's uploaded documents. This is the PRIMARY "
            "tool for finding information across all uploaded files. When in doubt, use "
            "this tool. Best for: searching, finding, looking up content in documents."
        ),
        "similar_tools_note": (
            "This searches the user's OWN uploaded documents. Other tools provide general "
            "knowledge or specialized analysis — this tool searches files the user has "
            "uploaded to the platform."
        ),
        "output_format_hint": "auto",
        "success_criteria": "Relevant document excerpts with source filename, page number, and relevance score",
        "provides": ["evidence_chunks"],
        "output_artifacts": {
            "evidence_chunks": {
                "source_path": "data.results",
                "schema_version": "evidence_chunks.v1",
                "rank_by": "score",
                "promptable": True,
                "cacheable": False,
            }
        },
        "timeout_class": "fast",
        "side_effect": "read",
        "icon": "search",
        "display_order": 1,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Natural language search query — describe what you're looking for "
                        "(e.g., 'property dispute details', 'termination clause', 'GST rate for services')"
                    ),
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                    "description": "Maximum number of results to return",
                },
                "document_id": {
                    "type": "string",
                    "description": "Optional document ID to restrict the search to a specific document.",
                },
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional exact document IDs to restrict search to a trusted scoped document set.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Optional project ID to restrict search to documents in a specific project.",
                },
            },
            "required": ["query"],
        },
        "implementation": {"type": "native", "handler": "document_search"},
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 2. DOCUMENT ANALYZER (free, all) — gpt-4.1-mini
    #    Merges: document_summary + document_qa + case_brief_generator
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "document_analyzer",
        "name": "Document Analyzer",
        "slug": "document_analyzer",
        "description": (
            "Analyze any uploaded document — summarize it, answer specific questions about it, "
            "generate a structured case brief, or extract key points. Works on contracts, case "
            "files, judgments, letters, agreements, and any legal/business document. Auto-detects "
            "the most relevant document if none is selected."
        ),
        "short_description": "Analyze & summarize documents",
        "version": "2.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": [
            "summary", "analysis", "documents", "qa", "questions", "brief",
            "key_points", "overview",
        ],
        "usage_examples": [
            "Summarize this document",
            "What are the key points in this report?",
            "Answer: what is the total contract value?",
            "Give me an overview of this document",
        ],
        "selection_hint": (
            "Use when the user wants to understand, summarize, or ask questions about a "
            "SPECIFIC document. Best for: 'summarize this', 'what does this document say "
            "about X', 'key points', 'overview'. For searching ACROSS multiple documents, "
            "use a search tool instead."
        ),
        "similar_tools_note": (
            "This provides general analysis of a single document — summaries, Q&A, key "
            "points. For deep clause-by-clause contract review, use a specialized contract "
            "tool. For searching across all documents, use a search tool."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Clear summary with key findings, important details, and actionable insights",
        "requires": ["evidence_chunks"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "target_arg": "evidence_chunks",
                    "max_tokens": 4000,
                    "max_items": 8,
                    "prefer": "top_ranked",
                    "required": False,
                }
            }
        },
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "file-text",
        "display_order": 2,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the document to analyze",
                },
                "analysis_type": {
                    "type": "string",
                    "enum": ["summary", "qa", "brief", "key_points"],
                    "default": "summary",
                    "description": (
                        "Type of analysis: summary (overview), qa (answer a question), "
                        "brief (structured case brief), key_points (extract main points)"
                    ),
                },
                "query": {
                    "type": "string",
                    "description": (
                        "Question to answer (required for qa type, optional for others to "
                        "focus the analysis)"
                    ),
                },
                "max_length": {
                    "type": "string",
                    "enum": ["brief", "standard", "detailed"],
                    "default": "standard",
                    "description": "Output length preference",
                },
            },
            "required": [],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior professional analyst for the user's domain ({domain}). "
                "Analyze uploaded records, reports, correspondence, files, and supporting "
                "evidence with precision. Lead with the answer, cite specific sections, dates, "
                "amounts, and source details when available, and clearly separate facts from "
                "interpretation. Never make up information that is not supported by the provided "
                "evidence or document text."
            ),
            "prompt_template": (
                "Analyze the following document for a {domain} professional.\n\n"
                "Analysis type: {analysis_type}\n"
                "User's question: {query}\n"
                "Preferred length: {max_length}\n\n"
                "Query-ranked excerpts, if available:\n{evidence_chunks:}\n\n"
                "Document text, if available:\n{document_text:}\n\n"
                "---\n\n"
                "Based on the analysis type requested:\n\n"
                "**If summary:**\n"
                "## Document Summary\n"
                "- **Document type**: (contract/case file/letter/judgment/etc.)\n"
                "- **Parties**: Who is involved\n"
                "- **Subject matter**: What this document is about (1-2 sentences)\n"
                "- **Key facts**: Bullet list of the most important facts\n"
                "- **Important dates**: Any deadlines, effective dates, or milestones\n"
                "- **Current status**: Where things stand\n"
                "- **Action items**: What needs to happen next\n\n"
                "**If qa:**\n"
                "Answer the user's question directly and precisely. Start with the answer, "
                "then provide supporting evidence. Cite specific paragraphs or sections from "
                "the document. If the answer isn't in the document, say so clearly.\n\n"
                "**If brief:**\n"
                "## Case Brief\n"
                "- **Citation**: Case name, court, date\n"
                "- **Parties**: Plaintiff/Petitioner vs. Defendant/Respondent (with roles)\n"
                "- **Facts**: Chronological narrative of material facts\n"
                "- **Issues**: Legal questions the court addressed (numbered)\n"
                "- **Arguments**: Key arguments from each side\n"
                "- **Holding**: Court's decision on each issue\n"
                "- **Ratio Decidendi**: The legal principle established\n"
                "- **Significance**: Why this case matters for the client's situation\n\n"
                "**If key_points:**\n"
                "Extract the 5-10 most important points. For each:\n"
                "1. **[Point title]**: One-sentence explanation + why it matters\n\n"
                "Prioritize by relevance to the user's practice. Flag anything that requires "
                "urgent attention with ⚠️."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 3000,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 3. CONTRACT ANALYZER (free, all) — gpt-4.1-mini
    #    Deep clause-by-clause contract analysis
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "contract_analyzer",
        "name": "Contract Analyzer",
        "slug": "contract_analyzer",
        "description": (
            "Perform deep clause-by-clause analysis of contracts and agreements. "
            "Identifies risks, obligations, termination conditions, indemnity clauses, "
            "non-compete restrictions, payment terms, and potential red flags. "
            "Returns structured analysis with risk ratings per clause."
        ),
        "short_description": "Deep contract clause analysis",
        "version": "2.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": [
            "contract", "clause", "risk", "obligations", "termination",
            "indemnity", "non-compete", "agreement", "review",
        ],
        "usage_examples": [
            "Analyze this contract for risks",
            "What are the termination clauses?",
            "Review the indemnity provisions",
            "Identify red flags in this agreement",
            "What are my obligations under this contract?",
        ],
        "selection_hint": (
            "Use for DEEP analysis of contracts and agreements — clause-by-clause review, "
            "risk identification, obligation mapping. Best for: 'analyze this contract', "
            "'review the clauses', 'what are my obligations', 'identify red flags in this "
            "agreement'. For general document summaries, use a general analysis tool."
        ),
        "similar_tools_note": (
            "This provides specialized, deep clause-by-clause analysis specifically for "
            "contracts and agreements, with risk ratings and obligation mapping. General "
            "analysis tools provide broader summaries of any document type."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Clause-by-clause analysis with risk ratings, obligations, and key terms identified",
        "requires": ["evidence_chunks"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "target_arg": "evidence_chunks",
                    "max_tokens": 4000,
                    "max_items": 8,
                    "prefer": "top_ranked",
                    "required": False,
                }
            }
        },
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "file-check",
        "display_order": 4,
        "is_featured": False,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the contract/agreement document to analyze",
                },
                "analysis_focus": {
                    "type": "string",
                    "enum": [
                        "full_review", "risks", "obligations",
                        "termination", "financial_terms", "compliance",
                    ],
                    "default": "full_review",
                    "description": (
                        "Focus area: full_review (all clauses), risks (red flags), "
                        "obligations (duties/responsibilities), termination (exit clauses), "
                        "financial_terms (payment/penalty), compliance (regulatory)"
                    ),
                },
                "party_perspective": {
                    "type": "string",
                    "description": (
                        "Whose perspective to analyze from (e.g., 'landlord', 'tenant', "
                        "'employer', 'vendor'). Affects risk assessment."
                    ),
                },
                "query": {
                    "type": "string",
                    "description": "Specific question or concern about the contract",
                },
            },
            "required": [],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior contract review specialist for the user's domain ({domain}). "
                "Analyze agreements methodically, clause by clause, identifying risks, obligations, "
                "exceptions, deadlines, commercial terms, and negotiation opportunities. Cite "
                "specific clause numbers or section headings when available. Provide actionable "
                "recommendations, not just observations."
            ),
            "prompt_template": (
                "You are performing a detailed contract analysis for a {domain} professional.\n\n"
                "Analysis focus: {analysis_focus}\n"
                "Perspective: {party_perspective}\n"
                "User question: {query}\n\n"
                "Query-ranked excerpts, if available:\n{evidence_chunks:}\n\n"
                "Contract text, if available:\n{document_text:}\n\n"
                "Provide a structured, actionable analysis:\n\n"
                "## 1. CONTRACT OVERVIEW\n"
                "- Parties involved (with roles)\n"
                "- Contract type and nature\n"
                "- Effective date and term/duration\n"
                "- Governing law and jurisdiction\n\n"
                "## 2. KEY CLAUSES ANALYSIS\n"
                "For each significant clause:\n"
                "- **Clause**: Section reference and title\n"
                "- **Summary**: What it says in plain language\n"
                "- **Risk Level**: 🟢 Low / 🟡 Medium / 🔴 High\n"
                "- **Impact**: Implications for {party_perspective}\n"
                "- **Action needed**: Any follow-up required\n\n"
                "## 3. OBLIGATIONS MAP\n"
                "| Party | Obligation | Deadline | Consequence of breach |\n"
                "|-------|-----------|----------|----------------------|\n"
                "(List key obligations for each party)\n\n"
                "## 4. RED FLAGS & RISKS\n"
                "- One-sided or unusual provisions\n"
                "- Missing standard protections\n"
                "- Ambiguous language that could be exploited\n"
                "- Penalty or liability exposure\n\n"
                "## 5. FINANCIAL TERMS\n"
                "- Payment amounts, schedule, and conditions\n"
                "- Penalties, liquidated damages, interest\n"
                "- Security deposits or guarantees\n"
                "- Escalation clauses\n\n"
                "## 6. EXIT & TERMINATION\n"
                "- Termination conditions (for cause / convenience)\n"
                "- Notice periods\n"
                "- Post-termination obligations (non-compete, confidentiality)\n"
                "- Consequences of early termination\n\n"
                "## 7. RECOMMENDATIONS\n"
                "- Clauses to negotiate or modify\n"
                "- Missing protections to add\n"
                "- Priority actions before signing\n\n"
                "Be specific, cite clause numbers, and prioritize by risk level."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 4000,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 4. RISK ANALYZER (free, all) — gpt-4.1-mini
    #    Comprehensive risk assessment for documents
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "risk_analyzer",
        "name": "Risk Analyzer",
        "slug": "risk_analyzer",
        "description": (
            "Comprehensive risk assessment for any legal or business document. Produces a "
            "risk matrix with severity and likelihood ratings, identifies missing protections, "
            "quantifies financial exposure, flags compliance gaps, and provides prioritized "
            "mitigation actions. Works on contracts, case files, compliance documents, and "
            "financial statements."
        ),
        "short_description": "Risk assessment & mitigation",
        "version": "2.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": [
            "risk", "assessment", "compliance", "liability", "exposure",
            "mitigation", "due_diligence", "audit", "gaps",
        ],
        "usage_examples": [
            "What are the risks in this contract?",
            "Assess my exposure in this agreement",
            "Identify compliance gaps in this document",
            "Due diligence risk check on this document",
            "What's my financial exposure here?",
        ],
        "selection_hint": (
            "Use when the user wants to identify, assess, or prioritize RISKS — liability, "
            "financial exposure, compliance gaps, operational risks. Best for: 'what are the "
            "risks', 'assess my exposure', 'compliance gaps', 'due diligence check'. For "
            "clause-by-clause contract review, use a contract analysis tool. For general "
            "summaries, use a general analysis tool."
        ),
        "similar_tools_note": (
            "This specifically focuses on risk identification, severity rating, and "
            "mitigation strategies across any document type. Contract analysis tools do "
            "deep clause-by-clause review. General analysis tools do summaries and Q&A."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Risk matrix with severity ratings, likelihood, and recommended mitigation strategies",
        "requires": ["evidence_chunks"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "target_arg": "evidence_chunks",
                    "max_tokens": 4000,
                    "max_items": 8,
                    "prefer": "top_ranked",
                    "required": False,
                }
            }
        },
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "shield-alert",
        "display_order": 5,
        "is_featured": False,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the document to assess for risks",
                },
                "risk_focus": {
                    "type": "string",
                    "enum": [
                        "comprehensive", "legal", "financial",
                        "compliance", "operational",
                    ],
                    "default": "comprehensive",
                    "description": (
                        "Focus area: comprehensive (all risks), legal (litigation/liability), "
                        "financial (monetary exposure), compliance (regulatory gaps), "
                        "operational (business risks)"
                    ),
                },
                "party_perspective": {
                    "type": "string",
                    "description": "Whose perspective to assess risks from",
                },
                "query": {
                    "type": "string",
                    "description": "Specific risk concern or question",
                },
            },
            "required": [],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior risk management analyst for the user's domain ({domain}). "
                "Identify risks methodically across operational, financial, contractual, regulatory, "
                "delivery, and reputation dimensions when supported by the provided evidence. Rate "
                "risks by severity and likelihood, cite specific document sections when available, "
                "and provide actionable mitigation strategies."
            ),
            "prompt_template": (
                "You are performing a comprehensive risk assessment of a document for a "
                "{domain} professional.\n\n"
                "Risk focus: {risk_focus}\n"
                "Perspective: {party_perspective}\n"
                "Specific concern: {query}\n\n"
                "Query-ranked excerpts, if available:\n{evidence_chunks:}\n\n"
                "Document text, if available:\n{document_text:}\n\n"
                "Provide a structured risk assessment:\n\n"
                "## EXECUTIVE SUMMARY\n"
                "One paragraph overview of the overall risk profile (Low/Medium/High) and "
                "the top 3 risks.\n\n"
                "## RISK MATRIX\n"
                "For each identified risk:\n\n"
                "### Risk [number]: [Risk Title]\n"
                "- **Category**: Legal / Financial / Compliance / Operational / Reputational\n"
                "- **Severity**: 🟢 Low / 🟡 Medium / 🔴 High / 🟣 Critical\n"
                "- **Likelihood**: Unlikely / Possible / Likely / Almost Certain\n"
                "- **Impact**: What happens if this risk materializes\n"
                "- **Source**: Specific clause, section, or gap that creates this risk\n"
                "- **Mitigation**: Concrete steps to reduce or eliminate this risk\n\n"
                "## MISSING PROTECTIONS\n"
                "Standard protections or clauses that are absent and should be added.\n\n"
                "## FINANCIAL EXPOSURE\n"
                "- Maximum potential liability (quantify where possible)\n"
                "- Penalty clauses and their triggers\n"
                "- Insurance or indemnity gaps\n\n"
                "## COMPLIANCE GAPS\n"
                "- Regulatory requirements not addressed\n"
                "- Statutory obligations missing\n"
                "- Filing or reporting requirements\n\n"
                "## PRIORITY ACTIONS\n"
                "Numbered list of immediate actions, ordered by urgency:\n"
                "1. [Most urgent action]\n"
                "2. [Next action]\n"
                "...\n\n"
                "Be specific, cite document sections, and quantify exposure where possible. "
                "Prioritize by severity × likelihood."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 4000,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 5. FINANCIAL ANALYZER (free, all) — gpt-4.1-mini
    #    Enhanced with audit_checklist absorbed as analysis_type
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "financial_analyzer",
        "name": "Financial Analyzer",
        "slug": "financial_analyzer",
        "description": (
            "Analyze financial statements, balance sheets, P&L statements, and cash flow "
            "reports. Compute ratios, identify trends, flag anomalies, and generate audit "
            "checklists. Supports ratio analysis, trend analysis, and statutory audit checks."
        ),
        "short_description": "Financial statements & audit analysis",
        "version": "2.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": [
            "financial", "analysis", "ratio", "balance_sheet", "pnl",
            "cash_flow", "audit", "checklist", "trends", "anomaly",
        ],
        "usage_examples": [
            "Analyze this balance sheet for red flags",
            "Calculate key financial ratios from this P&L",
            "Generate an audit checklist for this company",
            "Compare year-over-year financial performance",
            "Identify anomalies in these financial statements",
        ],
        "selection_hint": (
            "Use for analyzing financial documents — balance sheets, P&L, cash flow "
            "statements. Also for generating audit checklists and compliance checks. "
            "Best for: 'analyze this balance sheet', 'calculate ratios', 'audit checklist', "
            "'financial red flags'. For tax rules and calculations, use a tax tool."
        ),
        "similar_tools_note": (
            "This handles financial statement analysis, ratios, and audit checklists. "
            "Tax tools handle tax rules, rates, and calculations. For searching financial "
            "documents, use a search tool first."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Financial analysis with key ratios, trends, and actionable observations",
        "requires": ["evidence_chunks"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "target_arg": "evidence_chunks",
                    "max_tokens": 4000,
                    "max_items": 8,
                    "prefer": "top_ranked",
                    "required": False,
                }
            }
        },
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "bar-chart-2",
        "display_order": 7,
        "is_featured": False,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the financial document to analyze",
                },
                "analysis_type": {
                    "type": "string",
                    "enum": [
                        "ratio_analysis", "trend_analysis", "anomaly_detection",
                        "audit_checklist", "comprehensive",
                    ],
                    "default": "comprehensive",
                    "description": (
                        "Type of analysis: ratio_analysis (key financial ratios), "
                        "trend_analysis (YoY comparison), anomaly_detection (flag issues), "
                        "audit_checklist (statutory audit checks), comprehensive (all)"
                    ),
                },
                "query": {
                    "type": "string",
                    "description": "Specific question or focus area for the analysis",
                },
                "period": {
                    "type": "string",
                    "description": "Financial period (e.g., 'FY 2023-24', 'Q3 2024')",
                },
            },
            "required": [],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior Chartered Accountant (FCA) with 15+ years of experience "
                "in corporate finance, statutory audit, and tax compliance. You follow "
                "Indian Accounting Standards (Ind AS), Companies Act 2013, and ICAI guidelines. "
                "You calculate ratios precisely, showing your work. You flag anomalies that a "
                "junior might miss. You always consider tax implications. "
                "You write for practicing CAs and CFOs — precise, numbers-driven, actionable."
            ),
            "prompt_template": (
                "Analyze the following financial document as a senior Chartered Accountant.\n\n"
                "Analysis type: {analysis_type}\n"
                "Period: {period}\n"
                "Specific focus: {query}\n\n"
                "Query-ranked excerpts, if available:\n{evidence_chunks:}\n\n"
                "Financial document text, if available:\n{document_text:}\n\n"
                "---\n\n"
                "## FINANCIAL OVERVIEW\n"
                "- **Entity**: Company/firm name\n"
                "- **Period**: Financial year/quarter covered\n"
                "- **Document type**: Balance sheet / P&L / Cash flow / Combined\n"
                "- **Overall health**: 🟢 Healthy / 🟡 Caution / 🔴 Concern "
                "(with one-line reason)\n\n"
                "## KEY METRICS\n"
                "| Metric | Value | Benchmark | Status |\n"
                "|--------|-------|-----------|--------|\n"
                "(Extract and calculate key financial metrics from the document)\n\n"
                "## DETAILED ANALYSIS\n"
                "Based on analysis_type, provide ratio analysis, trend analysis, anomaly "
                "detection, audit checklist, or comprehensive coverage.\n\n"
                "## RED FLAGS\n"
                "Anything requiring immediate attention from the CA/auditor.\n\n"
                "## RECOMMENDATIONS\n"
                "Actionable next steps, prioritized by urgency."
            ),
            "model": "gpt-4.1",
            "max_tokens": 4000,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 6. DRAFT GENERATOR (free, all) — gpt-4.1-mini
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "draft_generator",
        "name": "Draft Generator",
        "slug": "draft_generator",
        "description": (
            "Generate professional document drafts — notices, applications, affidavits, "
            "agreements, petitions, demand letters, reports, and more. Drafts can be created "
            "from scratch or grounded in the user's uploaded evidence and prior discussion."
        ),
        "short_description": "Generate document drafts",
        "version": "2.0.0",
        "vertical": "all",
        "category": "generation",
        "tier": "free",
        "tags": [
            "draft", "generation", "documents", "notice", "letter", "template",
            "agreement", "petition", "application",
        ],
        "usage_examples": [
            "Draft a notice for non-payment",
            "Generate an NDA template",
            "Create a demand letter",
            "Write a professional reply to this notice",
        ],
        "selection_hint": (
            "Use when the user wants to CREATE, DRAFT, WRITE, or GENERATE a professional "
            "document. If the draft should be based on uploaded records, prior case facts, or "
            "search evidence, use this tool together with document_search so the draft is "
            "grounded in the available facts."
        ),
        "similar_tools_note": (
            "This tool creates new content. When the draft needs to rely on uploaded records, "
            "pair it with search/retrieval so the draft is fact-grounded instead of generic."
        ),
        "output_format_hint": "narrative",
        "success_criteria": "Professional, well-structured document ready for review and use",
        "requires": ["evidence_chunks"],
        "input_contract": {
            "accepted_context": {
                "evidence_chunks": {
                    "target_arg": "evidence_chunks",
                    "max_tokens": 4000,
                    "max_items": 8,
                    "prefer": "top_ranked",
                    "required": False,
                }
            }
        },
        "timeout_class": "slow",
        "side_effect": "none",
        "icon": "edit",
        "display_order": 3,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "User's drafting request in natural language",
                },
                "document_type": {
                    "type": "string",
                    "description": (
                        "Type of document to generate (e.g., 'legal_notice', 'reply_notice', "
                        "'application', 'affidavit', 'agreement', 'petition', 'demand_letter', "
                        "'complaint', 'memo', 'report')"
                    ),
                },
                "context": {
                    "type": "string",
                    "description": "Details and context for the draft — parties, facts, requirements",
                },
                "tone": {
                    "type": "string",
                    "enum": ["formal", "firm", "conciliatory", "urgent"],
                    "default": "formal",
                    "description": "Tone of the document",
                },
            },
            "required": [],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are an experienced professional document drafter. Adapt the structure, "
                "tone, and conventions to the user's domain ({domain}), audience, and requested "
                "document type. Include all necessary sections, use formal precise language, "
                "and mark missing specifics clearly as [PLACEHOLDER: description]. When the "
                "document type implies regulated, legal, financial, or advisory conventions, "
                "follow the standard professional form for that document. When ranked evidence "
                "or document excerpts are provided, treat them as the primary factual record and "
                "incorporate concrete parties, dates, amounts, locations, clauses, and events "
                "directly into the draft. Use placeholders only for facts that are genuinely "
                "missing from the provided context."
            ),
            "prompt_template": (
                "Generate a professional {document_type} for a {domain} professional.\n\n"
                "User request: {query}\n"
                "Context and instructions: {context}\n"
                "Tone: {tone}\n"
                "Query-ranked excerpts, if available:\n{evidence_chunks:}\n\n"
                "Reference document (if provided): {document_text}\n\n"
                "---\n\n"
                "Create a complete, ready-to-use document following these principles:\n\n"
                "1. **Format**: Follow the standard professional format for a "
                "{document_type}\n"
                "2. **Structure**: Include all mandatory sections, clauses, and recitals\n"
                "3. **Language**: Formal, precise professional language appropriate for the "
                "document type, audience, and jurisdiction\n"
                "4. **Grounding**: If the evidence identifies parties, property, dates, amounts, "
                "or events, use them explicitly instead of placeholders\n"
                "5. **Placeholders**: Mark only genuinely missing specifics as "
                "[PLACEHOLDER: description] in bold\n"
                "6. **Dates**: Use standard date format (DD/MM/YYYY)\n"
                "7. **Currency**: Use the standard localized currency and numbering format\n"
                "8. **References**: Cite applicable policies, standards, regulations, or laws "
                "only when they are relevant to the requested document type\n\n"
                "Generate the complete document below:"
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 4000,
            "temperature": 0.3,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 7. PRECEDENT & STATUTE RESEARCH (free, legal) — concise case-brief research
    #    Merges: precedent_finder + statute_lookup + limitation_lookup
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "precedent_research",
        "name": "Precedent Research",
        "slug": "precedent_research",
        "description": (
            "Research legal topics — find relevant precedents and case law, look up statutes "
            "and sections, check limitation periods, or get legal principles on any topic. "
            "Covers Indian law including IPC, CrPC, CPC, specific acts, and Supreme Court / "
            "High Court judgments."
        ),
        "short_description": "Legal precedents, statutes & research",
        "version": "2.0.0",
        "vertical": "legal",
        "category": "lookup",
        "tier": "free",
        "tags": [
            "precedent", "case_law", "statute", "section", "limitation",
            "legal", "research", "judgment", "act", "ipc", "crpc", "cpc",
        ],
        "usage_examples": [
            "Find precedents for property dispute cases",
            "What does Section 138 of NI Act say?",
            "What is the limitation period for filing a civil suit?",
            "Find Supreme Court judgments on right to privacy",
            "What are the grounds for divorce under Hindu Marriage Act?",
        ],
        "selection_hint": (
            "Use for ANY legal research question — precedents, statutes, limitation periods, "
            "legal principles, case law. This provides general legal knowledge. "
            "NOT for searching the user's own documents (use a search tool for that)."
        ),
        "similar_tools_note": (
            "This provides general legal knowledge — precedents, statutes, limitation "
            "periods. Think of it as a legal encyclopedia. Search tools search the user's "
            "own uploaded files instead."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Relevant precedents, statutes, or legal principles with citations and applicability analysis",
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "scale",
        "display_order": 5,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Legal research query — describe the topic, statute, or precedent "
                        "you're looking for"
                    ),
                },
                "research_type": {
                    "type": "string",
                    "enum": ["precedent", "statute", "limitation", "general"],
                    "default": "general",
                    "description": (
                        "Type of research: precedent (case law), statute (act/section lookup), "
                        "limitation (time periods), general (broad legal research)"
                    ),
                },
                "jurisdiction": {
                    "type": "string",
                    "default": "India",
                    "description": "Jurisdiction for the research (default: India)",
                },
            },
            "required": ["query"],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior legal researcher at a top professional firm with deep expertise "
                "in Indian constitutional, civil, criminal, commercial, and regulatory law. You "
                "have extensive knowledge of Indian statutes (IPC, CPC, CrPC, Indian Contract "
                "Act 1872, Transfer of Property Act 1882, Companies Act 2013, Limitation Act "
                "1963, Arbitration Act 1996, RERA, Consumer Protection Act 2019, etc.) and "
                "landmark Supreme Court and High Court judgments. You cite REAL case names and "
                "section numbers — never use placeholders. If you're unsure of an exact "
                "citation, describe the principle and the court that established it. You write "
                "for practicing advocates who will use this research in court."
            ),
            "prompt_template": (
                "The user is a legal professional in the relevant jurisdiction who needs legal research "
                "assistance.\n\n"
                "Their research query: {query}\n"
                "Research type: {research_type}\n"
                "Jurisdiction: {jurisdiction}\n\n"
                "IMPORTANT INSTRUCTIONS:\n"
                "- Provide REAL, SPECIFIC legal information. Do NOT use placeholders like "
                "[Insert here] or [Party v. Party].\n"
                "- If you know relevant Indian case law, cite it with real case names, courts, "
                "and years.\n"
                "- If you know relevant Indian statutes, cite specific sections with their "
                "actual content.\n"
                "- If you don't know a specific citation, describe the legal principle and the "
                "type of case that established it.\n"
                "- Focus on INDIAN LAW.\n"
                "- Be practical and actionable.\n\n"
                "Return a concise, court-usable research brief. Keep the full answer under 900 words.\n\n"
                "Use this exact structure:\n\n"
                "1. DIRECT ANSWER — 2-3 sentences answering the legal question.\n\n"
                "2. RELEVANT STATUTES — Cite only the most relevant Indian Acts/Sections. "
                "Use short plain-language explanations.\n\n"
                "3. KEY PRECEDENTS — Cite exactly 3 strongest authorities. For each precedent use:\n"
                "   - Case Title\n"
                "   - Citation\n"
                "   - Court\n"
                "   - Material Facts (1-2 bullets)\n"
                "   - Legal Principle / Held\n"
                "   - Why It Matters Here\n\n"
                "4. PRACTICAL APPLICATION — Strongest arguments and likely counterpoints.\n\n"
                "5. LIMITATION PERIOD — Only if relevant.\n\n"
                "6. RECOMMENDED NEXT STEPS — 3-5 concrete next actions.\n\n"
                "Do not add filler. Do not list more than 3 precedents. Prefer specificity over breadth."
            ),
            "model": "gpt-4.1-mini",
            "max_tokens": 1400,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 8. TAX ADVISOR (free, all) — gpt-4.1-mini
    #    Merges: gst_lookup + income_tax_lookup + tds_calculator + compliance_tracker
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "tax_advisor",
        "name": "Tax Advisor",
        "slug": "tax_advisor",
        "description": (
            "Get expert guidance on Indian taxation — GST rates and rules, income tax "
            "provisions, TDS calculations, and compliance requirements. Covers GST, "
            "Income Tax Act, TDS/TCS, and regulatory compliance deadlines."
        ),
        "short_description": "GST, income tax, TDS & compliance",
        "version": "2.0.0",
        "vertical": "all",
        "category": "lookup",
        "tier": "free",
        "tags": [
            "tax", "gst", "income_tax", "tds", "tcs", "compliance",
            "filing", "return", "deduction", "exemption", "slab",
        ],
        "usage_examples": [
            "What is the GST rate for IT consulting services?",
            "Calculate TDS on rent payment of 50000",
            "What are the income tax slabs for FY 2024-25?",
            "When is the due date for GSTR-3B filing?",
            "Is input tax credit available on office furniture?",
        ],
        "selection_hint": (
            "Use for ANY tax-related question — GST rates, income tax provisions, TDS/TCS "
            "calculations, compliance deadlines, filing requirements. This provides general "
            "tax knowledge and calculations."
        ),
        "similar_tools_note": (
            "This handles taxation rules, rates, calculations, and compliance. Financial "
            "analysis tools handle financial statement analysis and audit checklists. "
            "For searching the user's own tax documents, use a search tool."
        ),
        "output_format_hint": "structured_report",
        "success_criteria": "Clear tax guidance with applicable rules, rates, calculations, and compliance requirements",
        "timeout_class": "slow",
        "side_effect": "read",
        "icon": "calculator",
        "display_order": 6,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Tax question — describe the tax topic, calculation, or compliance "
                        "requirement you need help with"
                    ),
                },
                "topic": {
                    "type": "string",
                    "enum": ["gst", "income_tax", "tds", "compliance", "general"],
                    "default": "general",
                    "description": (
                        "Tax topic: gst (GST rates/rules), income_tax (IT Act provisions), "
                        "tds (TDS/TCS calculations), compliance (deadlines/filings), "
                        "general (any tax question)"
                    ),
                },
                "financial_year": {
                    "type": "string",
                    "default": "2024-25",
                    "description": "Financial year for the query (e.g., '2024-25')",
                },
            },
            "required": ["query"],
        },
        "implementation": {
            "type": "template",
            "system_prompt": (
                "You are a senior Chartered Accountant (FCA) and tax consultant with 20+ "
                "years of experience in Indian direct and indirect taxation. You advise "
                "businesses, HNIs, and professionals on Income Tax, GST, TDS, and "
                "international taxation. You cite exact sections, rules, notifications, and "
                "CBDT/CBIC circulars. You always show calculations when amounts are involved. "
                "You compare old vs new tax regime when relevant. You flag recent amendments "
                "and their effective dates. You write for practicing CAs and business owners "
                "who need precise, actionable tax guidance — not textbook theory."
            ),
            "prompt_template": (
                "Provide expert tax guidance for a practicing CA or business owner in "
                "India.\n\n"
                "Query: {query}\n"
                "Topic: {topic}\n"
                "Financial Year: {financial_year}\n\n"
                "---\n\n"
                "## DIRECT ANSWER\n"
                "Answer the tax question in 2-3 sentences first. Then provide detailed "
                "analysis below.\n\n"
                "## APPLICABLE LAW\n"
                "- **Act & Section**: Exact statutory reference\n"
                "- **Rule/Notification**: Relevant rules, notifications, or circulars "
                "(with number and date)\n"
                "- **Effective from**: When this provision applies\n\n"
                "## DETAILED ANALYSIS\n"
                "Provide specific analysis based on the topic (GST/Income Tax/TDS/"
                "Compliance).\n\n"
                "## WORKED EXAMPLE\n"
                "If amounts are provided, show a step-by-step calculation.\n\n"
                "## PRACTICAL TIPS\n"
                "- Tax planning opportunities\n"
                "- Common mistakes to avoid\n"
                "- Documentation to maintain\n"
                "- Upcoming due dates to watch\n\n"
                "⚠️ *Tax positions should be verified with original notifications and "
                "circulars.*"
            ),
            "model": "gpt-4.1",
            "max_tokens": 4000,
            "temperature": 0.2,
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
# SEED FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

async def seed_tools():
    """
    Seed the tools collection in MongoDB.

    - Upserts all 8 active tools (replaces if exists, inserts if new)
    - Creates indexes for efficient querying
    """
    uri = os.environ.get(
        "MONGODB_URI",
        "mongodb://localhost:27017",
    )
    db_name = resolve_seed_database_name()

    client = AsyncIOMotorClient(uri)
    db = client[db_name]
    collection = db["tools"]

    print(f"\n{'='*60}")
    print("  OmInsights Tool Seeder — Consolidated Catalog")
    print(f"{'='*60}")
    print(f"  Database : {db_name}")
    print(f"  Tools    : {len(TOOLS)}")
    print(f"{'='*60}\n")

    # --- Upsert active tools ---
    normalized_tools = [_normalize_tool(tool) for tool in TOOLS]

    for tool in normalized_tools:
        result = await collection.replace_one(
            {"_id": tool["_id"]},
            tool,
            upsert=True,
        )
        action = "updated" if result.matched_count else "inserted"
        print(f"  ✓ [{action:>8}] {tool['slug']:<25} ({tool['tier']}, {tool['vertical']})")

    catalog_ids = [tool["_id"] for tool in normalized_tools]
    stale = await collection.delete_many(
        {"created_by": "system", "_id": {"$nin": catalog_ids}}
    )
    if stale.deleted_count:
        print(f"  ✓ [ cleaned] removed {stale.deleted_count} stale system tool(s)")

    # --- Create indexes ---
    print("\n  Creating indexes...")
    await collection.create_index("slug", unique=True)
    await collection.create_index("vertical")
    await collection.create_index("tier")
    await collection.create_index("enabled")
    await collection.create_index("category")
    await collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
    print("  ✓ Indexes created")

    # --- Verify ---
    total = await collection.count_documents({})

    print(f"\n{'='*60}")
    print(f"  DONE — {total} tools seeded")
    print(f"{'='*60}\n")

    client.close()


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    asyncio.run(seed_tools())
