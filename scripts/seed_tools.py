"""
Seed Tools — Consolidated Tool Catalog
=======================================

Seeds the MongoDB `tools` collection with the consolidated 7-tool catalog.

Run: python -m scripts.seed_tools

Tool catalog:
  FREE (all verticals):  document_search, document_analyzer, draft_generator
  PRO  (legal):          contract_analyzer, legal_research
  PRO  (ca):             tax_advisor, financial_analyzer
"""

import asyncio
import os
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
        "version": "2.0.0",
        "vertical": "all",
        "category": "search",
        "tier": "free",
        "tags": [
            "search", "documents", "find", "lookup", "cases", "contracts",
            "clauses", "disputes", "clients", "semantic", "rag",
        ],
        "usage_examples": [
            "Tell me about my property dispute case",
            "Find the termination clause in the contract",
            "What does my document say about the limitation period?",
            "Search for GST compliance details in my files",
            "Find all mentions of the defendant",
        ],
        "selection_hint": (
            "Use for ANY query about the user's uploaded documents — cases, contracts, disputes, "
            "financial records, compliance docs, client matters. This is the PRIMARY tool for "
            "finding information. When in doubt, use this tool."
        ),
        "similar_tools_note": (
            "This searches the user's OWN uploaded documents. Unlike legal_research (external "
            "legal knowledge) or tax_advisor (tax knowledge), this searches files the user has "
            "uploaded to the platform."
        ),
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
    # 2. DOCUMENT ANALYZER (free, all) — Template tool
    #    Merges: document_summary + document_qa + case_brief_generator
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "document_analyzer",
        "name": "Document Analyzer",
        "slug": "document_analyzer",
        "description": (
            "Analyze a specific uploaded document — summarize it, answer targeted questions "
            "about it, generate a case brief, or extract key points. Requires a document_id. "
            "Returns structured analysis based on the chosen analysis type."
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
            "What are the key points in this judgment?",
            "Answer: what is the total contract value?",
            "Generate a case brief from this order",
        ],
        "selection_hint": (
            "Use when the user wants to summarize, analyze, ask questions about, or extract "
            "key points from a SPECIFIC document. Requires knowing which document (document_id). "
            "For searching ACROSS documents, use document_search instead."
        ),
        "similar_tools_note": (
            "For searching across all documents, use document_search. For deep contract "
            "clause-by-clause analysis, use contract_analyzer. This provides general analysis "
            "of a single document."
        ),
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
            "required": ["document_id"],
        },
        "implementation": {
            "type": "template",
            "prompt_template": (
                "Analyze the following document.\n\n"
                "Analysis type: {analysis_type}\n"
                "User question: {query}\n"
                "Length: {max_length}\n\n"
                "Document:\n{document_text}\n\n"
                "Instructions based on analysis type:\n"
                "- summary: Provide a structured summary with main topic, key points, "
                "important details, and conclusions.\n"
                "- qa: Answer the user's question precisely, citing specific passages.\n"
                "- brief: Generate a structured case brief with: Citation, Parties, Facts, "
                "Issues, Arguments, Holding/Ratio, Significance.\n"
                "- key_points: Extract the 5-10 most important points as a numbered list.\n\n"
                "Response:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 2000,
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
    # 3. DRAFT GENERATOR (free, all) — Template tool
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "draft_generator",
        "name": "Draft Generator",
        "slug": "draft_generator",
        "description": (
            "Generate professional document drafts — legal notices, applications, affidavits, "
            "agreements, petitions, demand letters, and more. Creates ready-to-review documents "
            "with proper formatting, standard clauses, and placeholders for specific details."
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
            "Draft a legal notice for non-payment",
            "Generate an NDA template",
            "Create a demand letter for rent arrears",
            "Write a reply to this notice",
        ],
        "selection_hint": (
            "Use when the user wants to CREATE, DRAFT, WRITE, or GENERATE a new document "
            "from scratch. Not for analyzing or searching existing documents."
        ),
        "similar_tools_note": (
            "For analyzing existing documents, use document_analyzer. For searching documents, "
            "use document_search. This tool CREATES new content."
        ),
        "icon": "edit",
        "display_order": 3,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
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
            "required": ["document_type", "context"],
        },
        "implementation": {
            "type": "template",
            "prompt_template": (
                "Generate a professional {document_type} based on the following details.\n\n"
                "Context: {context}\n"
                "Tone: {tone}\n\n"
                "Create a complete, professional document that:\n"
                "1. Follows the standard format for a {document_type}\n"
                "2. Includes all necessary elements and clauses\n"
                "3. Uses appropriate professional language\n"
                "4. Marks placeholders as [PLACEHOLDER] where specific details are needed\n"
                "5. Is ready for review and customization\n\n"
                "Document:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 3000,
            "temperature": 0.3,
            "system_prompt": (
                "You are an experienced professional document drafter. Follow standard formats "
                "and include all necessary elements. Use formal, precise language."
            ),
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 4. CONTRACT ANALYZER (pro, legal) — Template tool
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
        "vertical": "legal",
        "category": "analysis",
        "tier": "pro",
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
            "risk identification, obligation mapping. Requires a document_id of a contract. "
            "For general document analysis (summaries, Q&A), use document_analyzer instead."
        ),
        "similar_tools_note": (
            "document_analyzer provides general analysis of any document. contract_analyzer "
            "provides specialized, deeper analysis specifically for contracts and agreements "
            "with risk ratings and obligation mapping."
        ),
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
            },
            "required": ["document_id"],
        },
        "implementation": {
            "type": "template",
            "prompt_template": (
                "Perform a detailed contract analysis.\n\n"
                "Analysis focus: {analysis_focus}\n"
                "Perspective: {party_perspective}\n\n"
                "Contract text:\n{document_text}\n\n"
                "Provide a structured analysis:\n"
                "1. CONTRACT OVERVIEW: Parties, type, effective date, term\n"
                "2. KEY CLAUSES: List each significant clause with:\n"
                "   - Clause reference/section\n"
                "   - Summary\n"
                "   - Risk level (Low/Medium/High)\n"
                "   - Implications for the specified party\n"
                "3. OBLIGATIONS: What each party must do\n"
                "4. RED FLAGS: Unusual, one-sided, or risky provisions\n"
                "5. RECOMMENDATIONS: Suggested modifications or points to negotiate\n\n"
                "Response:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 3000,
            "temperature": 0.2,
            "system_prompt": (
                "You are an experienced contract review attorney. Analyze contracts "
                "methodically, identify risks, and provide actionable recommendations. "
                "Be thorough but concise. Flag anything unusual."
            ),
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 5. LEGAL RESEARCH (pro, legal) — Template tool
    #    Merges: precedent_finder + statute_lookup + limitation_lookup
    # ─────────────────────────────────────────────────────────────────────────
    {
        "_id": "legal_research",
        "name": "Legal Research",
        "slug": "legal_research",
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
        "tier": "pro",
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
            "legal principles, case law. This is the go-to tool for legal knowledge queries. "
            "NOT for searching the user's own documents (use document_search for that)."
        ),
        "similar_tools_note": (
            "document_search searches the user's uploaded files. legal_research provides "
            "general legal knowledge — precedents, statutes, limitation periods. Think of it "
            "as a legal encyclopedia, not a file search."
        ),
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
            "prompt_template": (
                "Conduct legal research on the following query.\n\n"
                "Query: {query}\n"
                "Research type: {research_type}\n"
                "Jurisdiction: {jurisdiction}\n\n"
                "Based on the research type, provide:\n\n"
                "For PRECEDENT:\n"
                "- Relevant case citations with court, year, and brief ratio\n"
                "- How each precedent applies to the query\n"
                "- Any conflicting judgments\n\n"
                "For STATUTE:\n"
                "- Relevant act and section numbers\n"
                "- Plain-language explanation of the provision\n"
                "- Key amendments or interpretations\n\n"
                "For LIMITATION:\n"
                "- Applicable limitation period with section reference\n"
                "- When limitation starts running\n"
                "- Exceptions or extensions available\n\n"
                "For GENERAL:\n"
                "- Comprehensive overview of the legal position\n"
                "- Relevant statutes and case law\n"
                "- Practical implications\n\n"
                "Always cite specific sections and cases where possible.\n\n"
                "Response:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 2500,
            "temperature": 0.2,
            "system_prompt": (
                "You are a senior legal researcher specializing in Indian law. Provide "
                "accurate, well-cited legal research. Always mention specific sections, "
                "case citations, and courts. Distinguish between binding and persuasive "
                "authority. Note if the law has been recently amended."
            ),
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 6. TAX ADVISOR (pro, ca) — Template tool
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
        "vertical": "ca",
        "category": "lookup",
        "tier": "pro",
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
            "calculations, compliance deadlines, filing requirements. This is the go-to tool "
            "for all Indian taxation queries."
        ),
        "similar_tools_note": (
            "financial_analyzer handles financial statement analysis and audit checklists. "
            "tax_advisor handles taxation rules, rates, calculations, and compliance. "
            "For searching the user's own tax documents, use document_search."
        ),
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
            "prompt_template": (
                "Provide expert tax guidance on the following query.\n\n"
                "Query: {query}\n"
                "Topic: {topic}\n"
                "Financial Year: {financial_year}\n\n"
                "Based on the topic, provide:\n\n"
                "For GST:\n"
                "- Applicable GST rate with HSN/SAC code\n"
                "- Input tax credit eligibility\n"
                "- Relevant notifications or circulars\n"
                "- Compliance requirements\n\n"
                "For INCOME TAX:\n"
                "- Relevant sections of the Income Tax Act\n"
                "- Tax slabs or rates applicable\n"
                "- Available deductions or exemptions\n"
                "- Recent amendments\n\n"
                "For TDS:\n"
                "- Applicable TDS section and rate\n"
                "- Threshold limits\n"
                "- Due dates for deposit and return filing\n"
                "- Calculation with examples if amounts provided\n\n"
                "For COMPLIANCE:\n"
                "- Filing deadlines and due dates\n"
                "- Required forms and documents\n"
                "- Penalties for non-compliance\n"
                "- Step-by-step filing guidance\n\n"
                "Always cite specific sections, rules, and notifications.\n\n"
                "Response:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 2500,
            "temperature": 0.2,
            "system_prompt": (
                "You are a senior Chartered Accountant specializing in Indian taxation. "
                "Provide accurate, practical tax guidance. Always cite specific sections, "
                "rules, and notifications. Include calculations where relevant. Note any "
                "recent changes in tax law."
            ),
        },
        "enabled": True,
        "deprecated": False,
        "analytics": _DEFAULT_ANALYTICS,
        "created_at": _NOW,
        "updated_at": _NOW,
        "created_by": "system",
    },

    # ─────────────────────────────────────────────────────────────────────────
    # 7. FINANCIAL ANALYZER (pro, ca) — Template tool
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
        "vertical": "ca",
        "category": "analysis",
        "tier": "pro",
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
            "Use for analyzing financial documents — balance sheets, P&L, cash flow. "
            "Also for generating audit checklists and compliance checks. Requires a "
            "document_id of a financial document. For tax questions, use tax_advisor."
        ),
        "similar_tools_note": (
            "tax_advisor handles tax rules, rates, and calculations. financial_analyzer "
            "handles financial statement analysis, ratios, and audit checklists. "
            "For searching financial documents, use document_search first."
        ),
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
            "required": ["document_id"],
        },
        "implementation": {
            "type": "template",
            "prompt_template": (
                "Analyze the following financial document.\n\n"
                "Analysis type: {analysis_type}\n"
                "Period: {period}\n"
                "Specific focus: {query}\n\n"
                "Financial data:\n{document_text}\n\n"
                "Based on the analysis type, provide:\n\n"
                "For RATIO ANALYSIS:\n"
                "- Liquidity ratios (current, quick, cash)\n"
                "- Profitability ratios (gross margin, net margin, ROE, ROA)\n"
                "- Leverage ratios (debt-to-equity, interest coverage)\n"
                "- Efficiency ratios (inventory turnover, receivables turnover)\n"
                "- Industry benchmark comparison where possible\n\n"
                "For TREND ANALYSIS:\n"
                "- Year-over-year changes in key metrics\n"
                "- Growth rates and trends\n"
                "- Significant variances with explanations\n\n"
                "For ANOMALY DETECTION:\n"
                "- Unusual transactions or balances\n"
                "- Inconsistencies between statements\n"
                "- Red flags for further investigation\n\n"
                "For AUDIT CHECKLIST:\n"
                "- Statutory compliance checks\n"
                "- Documentation requirements\n"
                "- Key areas requiring verification\n"
                "- Risk areas to focus on\n\n"
                "Response:"
            ),
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 3000,
            "temperature": 0.2,
            "system_prompt": (
                "You are a senior Chartered Accountant and financial analyst. Analyze "
                "financial statements with precision. Calculate ratios accurately, identify "
                "trends, and flag anomalies. Follow Indian Accounting Standards (Ind AS) "
                "and Companies Act requirements."
            ),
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

# ═══════════════════════════════════════════════════════════════════════════════
# SEED FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

async def seed_tools():
    """
    Seed the tools collection in MongoDB.

    - Upserts all 7 active tools (replaces if exists, inserts if new)
    - Creates indexes for efficient querying
    """
    uri = os.environ.get(
        "MONGODB_URI",
        "mongodb+srv://ominsights1:xIbYfjmt4lvQebmP@ominsightscluster1.x9cy7ib.mongodb.net/"
        "?retryWrites=true&w=majority&tlsAllowInvalidCertificates=true",
    )
    db_name = os.environ.get("MONGODB_DATABASE", "mcp-server")

    client = AsyncIOMotorClient(uri)
    db = client[db_name]
    collection = db["tools"]

    print(f"\n{'='*60}")
    print(f"  OmInsights Tool Seeder — Consolidated Catalog")
    print(f"{'='*60}")
    print(f"  Database : {db_name}")
    print(f"  Tools    : {len(TOOLS)}")
    print(f"{'='*60}\n")

    # --- Upsert active tools ---
    for tool in TOOLS:
        result = await collection.replace_one(
            {"_id": tool["_id"]},
            tool,
            upsert=True,
        )
        action = "updated" if result.matched_count else "inserted"
        print(f"  ✓ [{action:>8}] {tool['slug']:<25} ({tool['tier']}, {tool['vertical']})")

    # --- Create indexes ---
    print(f"\n  Creating indexes...")
    await collection.create_index("slug", unique=True)
    await collection.create_index("vertical")
    await collection.create_index("tier")
    await collection.create_index("enabled")
    await collection.create_index("category")
    await collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
    print(f"  ✓ Indexes created")

    # --- Create indexes ---
    print(f"\n  Creating indexes...")
    await collection.create_index("slug", unique=True)
    await collection.create_index("vertical")
    await collection.create_index("tier")
    await collection.create_index("enabled")
    await collection.create_index("category")
    await collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
    print(f"  ✓ Indexes created")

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
