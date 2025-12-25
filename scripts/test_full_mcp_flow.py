#!/usr/bin/env python3
"""
Full MCP Flow Test
Simulates what Context Engine should do when calling MCP tools
"""

import asyncio
from mcp import ClientSession
from mcp.client.sse import sse_client


async def simulate_context_engine_query(query: str, business_id: str):
    """
    Simulates how Context Engine should interact with MCP server.
    
    Flow:
    1. Connect to MCP server via SSE
    2. List available tools
    3. Select appropriate tool based on query
    4. Call tool with parameters
    5. Return result
    """
    
    server_url = "http://localhost:8000/sse"
    
    print(f"\n{'='*60}")
    print(f"Query: {query}")
    print(f"Business: {business_id}")
    print(f"{'='*60}")
    
    async with sse_client(server_url) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            
            # Simple tool selection based on query keywords
            query_lower = query.lower()
            
            if "coffee" in query_lower or "menu" in query_lower or "drink" in query_lower:
                tool_name = "search_menu"
                args = {"business_id": business_id}
                if "coffee" in query_lower:
                    args["category"] = "coffee"
            elif "hour" in query_lower or "open" in query_lower or "location" in query_lower:
                tool_name = "get_business_info"
                args = {"business_id": business_id}
            elif "wifi" in query_lower or "faq" in query_lower or "question" in query_lower:
                tool_name = "search_faqs"
                args = {"business_id": business_id}
                if "wifi" in query_lower:
                    args["query"] = "wifi"
            elif "promotion" in query_lower or "offer" in query_lower or "discount" in query_lower:
                tool_name = "get_promotions"
                args = {"business_id": business_id}
            elif "policy" in query_lower or "refund" in query_lower:
                tool_name = "get_policies"
                args = {"business_id": business_id}
            else:
                tool_name = "get_business_info"
                args = {"business_id": business_id}
            
            print(f"\n🔧 Selected Tool: {tool_name}")
            print(f"📝 Arguments: {args}")
            
            # Call the tool
            result = await session.call_tool(tool_name, arguments=args)
            
            # Parse result
            import json
            content = result.content[0].text if result.content else "{}"
            data = json.loads(content)
            
            print(f"\n✅ Result:")
            print(json.dumps(data, indent=2)[:500])
            
            return data


async def main():
    """Test various queries"""
    
    business_id = "drunken_monkey_hyd_001"
    
    test_queries = [
        "What coffee drinks do you have?",
        "What are your opening hours?",
        "Do you have WiFi?",
        "Any promotions or discounts?",
    ]
    
    print("\n" + "="*60)
    print("🧪 Testing MCP Flow (Simulating Context Engine)")
    print("="*60)
    
    for query in test_queries:
        try:
            await simulate_context_engine_query(query, business_id)
        except Exception as e:
            print(f"❌ Error: {e}")
    
    print("\n" + "="*60)
    print("✅ All tests completed!")
    print("="*60)


if __name__ == "__main__":
    asyncio.run(main())
