# mcp_server/config/tool_registry.py

# Define tool categories or tags for grouping in OpenAPI or custom docs
# mcp_server/config/tool_registry.py
#TODO: Find a way to minimize tool registry not to make it too large
TOOL_TAGS = {
    "sales": {
        "description": "Tools for analyzing and comparing sales data",
        "tools": [
            {
                "file_name": "summary_tool",
                "method_name": "get_sales_summary",
                "endpoint": "/summary",
                "description": "Generates an AI-based summary of sales data for a specific time range.",
                "prompt_template": "Summarize sales for {business_id} in {region} from {date_range.start_date} to {date_range.end_date}",
                "tags": ["sales", "summary"]
            },
            {
                "file_name": "compare_tool",
                "method_name": "compare_sales_metrics",
                "endpoint": "/compare",
                "description": "Compares any sales metric (like revenue or volume) between two dates.",
                "tags": ["sales", "Compare"]
            }
        ]
    },
#TODO : Add Retail and Legal endpoints
    "retrieval": {
        "description": "Tools for querying unstructured data from AOSS",
        "tools": [
            {
                "file_name": "aoss_tool",
                "method_name": "query_aoss",
                "endpoint": "/query_aoss",
                "description": "Retrieves relevant chunks from AOSS based on query meaning with optional filters",
                "tags": ["aoss", "retrieval", "vectorstore"]
             }
        ]
    }
}
