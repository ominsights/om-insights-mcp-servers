#!/usr/bin/env python3
"""
Test MCP Protocol Connection
Tests that the MCP server responds correctly via SSE transport
"""

import asyncio
import httpx
from mcp import ClientSession
from mcp.client.sse import sse_client


async def test_mcp_connection():
    """Test MCP server connection and list tools"""
    
    print("=" * 60)
    print("Testing MCP Protocol Connection")
    print("=" * 60)
    
    server_url = "http://localhost:8000/sse"
    
    try:
        print(f"\n📡 Connecting to MCP server at {server_url}...")
        
        async with sse_client(server_url) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                # Initialize the session
                print("🔄 Initializing MCP session...")
                await session.initialize()
                print("✅ Session initialized!")
                
                # List available tools
                print("\n📋 Listing available tools...")
                tools = await session.list_tools()
                
                print(f"\n🔧 Found {len(tools.tools)} tools:")
                for tool in tools.tools:
                    print(f"  ✅ {tool.name}: {tool.description[:50]}...")
                
                # Test calling a tool
                print("\n🧪 Testing search_menu tool...")
                result = await session.call_tool(
                    "search_menu",
                    arguments={"business_id": "drunken_monkey_hyd_001", "category": "coffee"}
                )
                
                print(f"✅ Tool call successful!")
                print(f"   Result: {str(result.content)[:200]}...")
                
                print("\n" + "=" * 60)
                print("✅ MCP Protocol Test PASSED!")
                print("=" * 60)
                
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True


if __name__ == "__main__":
    asyncio.run(test_mcp_connection())
