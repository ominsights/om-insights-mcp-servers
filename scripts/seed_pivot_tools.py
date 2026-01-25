"""
Seed Pivot Tools
================

Seeds the MongoDB `tools` collection with MVP tools for the pivot.

Run: python -m scripts.seed_pivot_tools
"""

import asyncio
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
import os

# Tool definitions for MVP
MVP_TOOLS = [
    # =========================================================================
    # FREE TIER TOOLS (3)
    # =========================================================================
    {
        "_id": "tool_document_search",
        "name": "Document Search",
        "slug": "document_search",
        "description": "Search across all your uploaded documents using natural language. Find relevant passages, cases, and information instantly.",
        "short_description": "Search your documents",
        "version": "1.0.0",
        "vertical": "all",
        "category": "search",
        "tier": "free",
        "tags": ["search", "documents", "semantic", "rag"],
        "icon": "search",
        "display_order": 1,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to search for in your documents"
                },
                "limit": {
                    "type": "integer",
                    "default": 5,
                    "description": "Maximum results to return"
                },
                "document_types": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Filter by document type (optional)"
                }
            },
            "required": ["query"]
        },
        "output_schema": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "document_id": {"type": "string"},
                            "filename": {"type": "string"},
                            "snippet": {"type": "string"},
                            "relevance_score": {"type": "number"},
                            "page_number": {"type": "integer"}
                        }
                    }
                },
                "total_found": {"type": "integer"}
            }
        },
        "implementation": {
            "type": "native",
            "handler": "tools.core.document_search.DocumentSearchTool"
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    {
        "_id": "tool_document_summary",
        "name": "Document Summary",
        "slug": "document_summary",
        "description": "Generate a concise summary of any document. Extracts key points, main arguments, and important details.",
        "short_description": "Summarize documents",
        "version": "1.0.0",
        "vertical": "all",
        "category": "analysis",
        "tier": "free",
        "tags": ["summary", "analysis", "documents"],
        "icon": "file-text",
        "display_order": 2,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the document to summarize"
                },
                "max_length": {
                    "type": "string",
                    "enum": ["brief", "standard", "detailed"],
                    "default": "standard",
                    "description": "Summary length"
                },
                "focus_areas": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Specific areas to focus on (optional)"
                }
            },
            "required": ["document_id"]
        },
        "implementation": {
            "type": "template",
            "prompt_template": """Summarize the following document. 
Focus on: {focus_areas}
Length: {max_length}

Document:
{document_text}

Provide a clear, structured summary with:
1. Main topic/purpose
2. Key points
3. Important details
4. Conclusions (if any)

Summary:""",
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 1000,
            "temperature": 0.3
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    {
        "_id": "tool_client_lookup",
        "name": "Client Lookup",
        "slug": "client_lookup",
        "description": "Find client information, case history, and related documents. Search by name, case number, or any identifier.",
        "short_description": "Find client info",
        "version": "1.0.0",
        "vertical": "all",
        "category": "lookup",
        "tier": "free",
        "tags": ["client", "lookup", "search"],
        "icon": "user-search",
        "display_order": 3,
        "is_featured": False,
        "input_schema": {
            "type": "object",
            "properties": {
                "search_term": {
                    "type": "string",
                    "description": "Client name, case number, or identifier"
                },
                "include_documents": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include related documents"
                }
            },
            "required": ["search_term"]
        },
        "implementation": {
            "type": "template",
            "prompt_template": """Search for client information in the user's documents.

Search term: {search_term}
Include documents: {include_documents}

Documents to search:
{document_context}

Find and extract:
1. Client name and details
2. Related case numbers
3. Key dates and events
4. Related documents (if requested)

Results:""",
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 800,
            "temperature": 0.2
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    
    # =========================================================================
    # PRO TIER TOOLS (Legal Vertical)
    # =========================================================================
    {
        "_id": "tool_precedent_finder",
        "name": "Precedent Finder",
        "slug": "precedent_finder",
        "description": "Find relevant court judgments and legal precedents. Searches Supreme Court, High Court decisions and legal databases.",
        "short_description": "Find case precedents",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "search",
        "tier": "pro",
        "tags": ["precedent", "cases", "legal", "judgments"],
        "icon": "scale",
        "display_order": 10,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Legal issue or topic to find precedents for"
                },
                "court": {
                    "type": "string",
                    "enum": ["all", "supreme_court", "high_court"],
                    "default": "all",
                    "description": "Filter by court"
                },
                "year_from": {
                    "type": "integer",
                    "description": "Filter cases from this year"
                },
                "limit": {
                    "type": "integer",
                    "default": 5,
                    "description": "Maximum results"
                }
            },
            "required": ["query"]
        },
        "implementation": {
            "type": "native",
            "handler": "tools.implementations.legal.precedent_finder.PrecedentFinderTool"
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    {
        "_id": "tool_contract_analyzer",
        "name": "Contract Analyzer",
        "slug": "contract_analyzer",
        "description": "Analyze contracts for key clauses, risks, and obligations. Identifies important terms and potential issues.",
        "short_description": "Analyze contracts",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "analysis",
        "tier": "pro",
        "tags": ["contract", "analysis", "legal", "risk"],
        "icon": "file-check",
        "display_order": 11,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "ID of the contract document"
                },
                "analysis_type": {
                    "type": "string",
                    "enum": ["full", "risks", "obligations", "key_terms"],
                    "default": "full",
                    "description": "Type of analysis"
                }
            },
            "required": ["document_id"]
        },
        "implementation": {
            "type": "template",
            "prompt_template": """Analyze this contract document.

Analysis type: {analysis_type}

Contract text:
{document_text}

Provide a structured analysis including:
1. Parties involved
2. Key terms and conditions
3. Obligations of each party
4. Important dates and deadlines
5. Potential risks or concerns
6. Missing or unclear clauses
7. Recommendations

Analysis:""",
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 2000,
            "temperature": 0.2
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    {
        "_id": "tool_limitation_lookup",
        "name": "Limitation Period Lookup",
        "slug": "limitation_lookup",
        "description": "Find limitation periods for different types of legal actions. Quick reference for filing deadlines.",
        "short_description": "Check limitation periods",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "lookup",
        "tier": "pro",
        "tags": ["limitation", "deadline", "legal", "reference"],
        "icon": "clock",
        "display_order": 12,
        "is_featured": False,
        "input_schema": {
            "type": "object",
            "properties": {
                "case_type": {
                    "type": "string",
                    "description": "Type of case or legal action"
                },
                "jurisdiction": {
                    "type": "string",
                    "default": "india",
                    "description": "Jurisdiction"
                }
            },
            "required": ["case_type"]
        },
        "implementation": {
            "type": "template",
            "prompt_template": """Find the limitation period for the following type of legal action.

Case type: {case_type}
Jurisdiction: {jurisdiction}

Provide:
1. Applicable limitation period
2. Relevant statute/article (e.g., Limitation Act, 1963)
3. When limitation starts running
4. Any exceptions or extensions
5. Key precedents on this limitation

Response:""",
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 800,
            "temperature": 0.1,
            "system_prompt": "You are a legal expert specializing in Indian law. Provide accurate information about limitation periods under the Limitation Act, 1963 and other relevant statutes."
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
    {
        "_id": "tool_draft_generator",
        "name": "Draft Generator",
        "slug": "draft_generator",
        "description": "Generate legal document drafts from templates. Creates notices, applications, and other legal documents.",
        "short_description": "Generate legal drafts",
        "version": "1.0.0",
        "vertical": "legal",
        "category": "generation",
        "tier": "pro",
        "tags": ["draft", "generation", "legal", "documents"],
        "icon": "edit",
        "display_order": 13,
        "is_featured": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "enum": ["legal_notice", "application", "reply", "affidavit", "agreement"],
                    "description": "Type of document to generate"
                },
                "context": {
                    "type": "string",
                    "description": "Context and details for the draft"
                },
                "parties": {
                    "type": "object",
                    "description": "Party details (names, addresses)"
                },
                "tone": {
                    "type": "string",
                    "enum": ["formal", "firm", "conciliatory"],
                    "default": "formal",
                    "description": "Tone of the document"
                }
            },
            "required": ["document_type", "context"]
        },
        "implementation": {
            "type": "template",
            "prompt_template": """Generate a {document_type} based on the following details.

Context: {context}
Parties: {parties}
Tone: {tone}

Create a professional legal document that:
1. Follows standard format for {document_type}
2. Includes all necessary legal elements
3. Uses appropriate legal language
4. Is ready for review and customization

[Generate the complete document with placeholders marked as [PLACEHOLDER] where specific details are needed]

Document:""",
            "model": "anthropic.claude-3-haiku-20240307-v1:0",
            "max_tokens": 3000,
            "temperature": 0.3,
            "system_prompt": "You are an experienced legal professional drafting documents for Indian courts and legal proceedings. Follow standard formats and include all necessary legal elements."
        },
        "enabled": True,
        "deprecated": False,
        "analytics": {
            "total_executions": 0,
            "executions_this_month": 0,
            "success_rate": 1.0,
            "avg_latency_ms": 0,
            "last_executed_at": None
        },
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "created_by": "system"
    },
]


async def seed_tools():
    """Seed the tools collection."""
    # Get MongoDB connection
    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    database_name = os.getenv("MONGODB_DATABASE", "ominsights")
    
    print(f"Connecting to MongoDB: {mongodb_uri}")
    client = AsyncIOMotorClient(mongodb_uri)
    db = client[database_name]
    
    # Get tools collection
    tools_collection = db["tools"]
    
    # Clear existing tools (optional - comment out to preserve)
    # await tools_collection.delete_many({})
    # print("Cleared existing tools")
    
    # Insert tools
    for tool in MVP_TOOLS:
        # Use upsert to avoid duplicates
        result = await tools_collection.update_one(
            {"_id": tool["_id"]},
            {"$set": tool},
            upsert=True
        )
        if result.upserted_id:
            print(f"✅ Created: {tool['name']} ({tool['tier']})")
        else:
            print(f"🔄 Updated: {tool['name']} ({tool['tier']})")
    
    # Create indexes
    await tools_collection.create_index("slug", unique=True)
    await tools_collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
    await tools_collection.create_index("category")
    await tools_collection.create_index("tags")
    print("\n✅ Created indexes")
    
    # Print summary
    total = await tools_collection.count_documents({})
    free_count = await tools_collection.count_documents({"tier": "free"})
    pro_count = await tools_collection.count_documents({"tier": "pro"})
    
    print(f"\n📊 Summary:")
    print(f"   Total tools: {total}")
    print(f"   Free tier: {free_count}")
    print(f"   Pro tier: {pro_count}")
    
    client.close()
    print("\n✅ Seeding complete!")


if __name__ == "__main__":
    asyncio.run(seed_tools())
