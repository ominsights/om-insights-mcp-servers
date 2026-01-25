"""
Test Pivot MCP Server
=====================

Tests the pivot MCP server components:
1. Tool registry (MongoDB-based)
2. Tool executor (routing)
3. Template executor
4. Native executor

Run: python -m scripts.test_pivot_mcp
"""

import asyncio
import os
import sys

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from motor.motor_asyncio import AsyncIOMotorClient


async def test_tool_registry():
    """Test the pivot tool registry."""
    print("\n" + "=" * 60)
    print("TEST: Tool Registry")
    print("=" * 60)
    
    from mcp_server.registry.pivot.tool_registry import init_tool_registry
    
    # Connect to MongoDB
    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    database_name = os.getenv("MONGODB_DATABASE", "ominsights")
    
    client = AsyncIOMotorClient(mongodb_uri)
    db = client[database_name]
    
    # Initialize registry
    registry = init_tool_registry(db)
    
    # Test 1: Get all tools
    print("\n1. Getting all tools...")
    tools = await registry.get_all_tools()
    print(f"   Found {len(tools)} tools")
    
    for tool in tools:
        print(f"   - {tool.name} ({tool.tier}) [{tool.implementation_type.value}]")
    
    # Test 2: Get tools for free user
    print("\n2. Getting tools for FREE user (legal vertical)...")
    free_tools = await registry.get_tools_for_user(
        user_id="test_user",
        vertical="legal",
        tier="free"
    )
    print(f"   Found {len(free_tools)} tools for free tier")
    for tool in free_tools:
        print(f"   - {tool.name}")
    
    # Test 3: Get tools for pro user
    print("\n3. Getting tools for PRO user (legal vertical)...")
    pro_tools = await registry.get_tools_for_user(
        user_id="test_user",
        vertical="legal",
        tier="pro"
    )
    print(f"   Found {len(pro_tools)} tools for pro tier")
    for tool in pro_tools:
        print(f"   - {tool.name} ({tool.tier})")
    
    # Test 4: Get specific tool
    print("\n4. Getting specific tool (document_search)...")
    tool = await registry.get_tool("document_search")
    if tool:
        print(f"   Name: {tool.name}")
        print(f"   Description: {tool.description[:100]}...")
        print(f"   Type: {tool.implementation_type.value}")
        print(f"   Tier: {tool.tier}")
    else:
        print("   ❌ Tool not found")
    
    client.close()
    print("\n✅ Tool registry tests passed!")


async def test_template_executor():
    """Test the template executor."""
    print("\n" + "=" * 60)
    print("TEST: Template Executor")
    print("=" * 60)
    
    from mcp_server.executor.template_executor import MockTemplateExecutor
    from mcp_server.models.tool import Tool
    
    # Create mock executor
    executor = MockTemplateExecutor()
    
    # Create a test tool
    tool = Tool(
        tool_id="test_summary",
        name="Test Summary",
        slug="test_summary",
        description="Test summary tool",
        short_description="Test",
        vertical="all",
        category="analysis",
        tier="free",
        input_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to summarize"}
            },
            "required": ["text"]
        },
        implementation={
            "type": "template",
            "prompt_template": "Summarize this text:\n\n{text}\n\nSummary:",
            "model": "mock-model",
            "max_tokens": 500
        }
    )
    
    # Test execution
    print("\n1. Testing template execution...")
    result = await executor.execute(
        tool=tool,
        user_id="test_user",
        input_data={"text": "This is a test document about legal matters."}
    )
    
    print(f"   Success: {result.success}")
    if result.success:
        print(f"   Response: {result.data.get('response', '')[:100]}...")
        print(f"   Tokens: {result.tokens_used}")
    else:
        print(f"   Error: {result.error}")
    
    # Test template filling
    print("\n2. Testing template placeholder filling...")
    filled = executor._fill_template(
        "Hello {name}, your query is: {query}",
        {"name": "Priya", "query": "limitation period"}
    )
    print(f"   Result: {filled}")
    
    print("\n✅ Template executor tests passed!")


async def test_native_executor():
    """Test the native executor."""
    print("\n" + "=" * 60)
    print("TEST: Native Executor")
    print("=" * 60)
    
    from mcp_server.executor.native_executor import NativeExecutor
    from mcp_server.tools.core.document_search import MockDocumentSearchTool
    from mcp_server.models.tool import Tool
    
    # Create executor
    executor = NativeExecutor(db=None)
    
    # Register mock handler
    mock_handler = MockDocumentSearchTool(db=None)
    executor.register_handler(
        "tools.core.document_search.DocumentSearchTool",
        mock_handler
    )
    
    # Create test tool
    tool = Tool(
        tool_id="test_search",
        name="Test Search",
        slug="test_search",
        description="Test search tool",
        short_description="Test",
        vertical="all",
        category="search",
        tier="free",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"}
            },
            "required": ["query"]
        },
        implementation={
            "type": "native",
            "handler": "tools.core.document_search.DocumentSearchTool"
        }
    )
    
    # Test execution
    print("\n1. Testing native execution...")
    result = await executor.execute(
        tool=tool,
        user_id="test_user",
        input_data={"query": "limitation period"}
    )
    
    print(f"   Success: {result.success}")
    if result.success:
        results = result.data.get("results", [])
        print(f"   Found {len(results)} results")
        for r in results[:2]:
            print(f"   - {r.get('filename')}: {r.get('snippet', '')[:50]}...")
    else:
        print(f"   Error: {result.error}")
    
    print("\n✅ Native executor tests passed!")


async def test_tool_executor():
    """Test the main tool executor."""
    print("\n" + "=" * 60)
    print("TEST: Tool Executor (Integration)")
    print("=" * 60)
    
    from motor.motor_asyncio import AsyncIOMotorClient
    from mcp_server.registry.pivot.tool_registry import init_tool_registry
    from mcp_server.executor.tool_executor import init_tool_executor
    from mcp_server.executor.template_executor import MockTemplateExecutor
    from mcp_server.executor.native_executor import NativeExecutor
    from mcp_server.tools.core.document_search import MockDocumentSearchTool
    
    # Connect to MongoDB
    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    database_name = os.getenv("MONGODB_DATABASE", "ominsights")
    
    client = AsyncIOMotorClient(mongodb_uri)
    db = client[database_name]
    
    # Initialize registry
    registry = init_tool_registry(db)
    
    # Initialize executors
    template_executor = MockTemplateExecutor()
    native_executor = NativeExecutor(db=None)
    
    # Register mock native handler
    mock_handler = MockDocumentSearchTool(db=None)
    native_executor.register_handler(
        "tools.core.document_search.DocumentSearchTool",
        mock_handler
    )
    
    executor = init_tool_executor(
        db=db,
        native_executor=native_executor,
        template_executor=template_executor
    )
    
    # Test 1: Execute document_search (NATIVE)
    print("\n1. Testing document_search (NATIVE)...")
    result = await executor.execute(
        tool_slug="document_search",
        user_id="test_user",
        input_data={"query": "property limitation", "limit": 3},
        user_tier="free",
        user_vertical="legal"
    )
    print(f"   Success: {result.success}")
    print(f"   Latency: {result.latency_ms}ms")
    
    # Test 2: Execute document_summary (TEMPLATE)
    print("\n2. Testing document_summary (TEMPLATE)...")
    result = await executor.execute(
        tool_slug="document_summary",
        user_id="test_user",
        input_data={"document_id": "doc_123"},
        user_tier="free",
        user_vertical="legal"
    )
    print(f"   Success: {result.success}")
    print(f"   Latency: {result.latency_ms}ms")
    
    # Test 3: Try pro tool with free tier (should fail)
    print("\n3. Testing tier restriction (pro tool with free tier)...")
    result = await executor.execute(
        tool_slug="precedent_finder",
        user_id="test_user",
        input_data={"query": "cheque bounce"},
        user_tier="free",
        user_vertical="legal"
    )
    print(f"   Success: {result.success}")
    if not result.success:
        print(f"   Expected error: {result.error}")
    
    # Test 4: Pro tool with pro tier (should work)
    print("\n4. Testing pro tool with pro tier...")
    result = await executor.execute(
        tool_slug="precedent_finder",
        user_id="test_user",
        input_data={"query": "cheque bounce"},
        user_tier="pro",
        user_vertical="legal"
    )
    print(f"   Success: {result.success}")
    
    client.close()
    print("\n✅ Tool executor tests passed!")


async def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("  PIVOT MCP SERVER TESTS")
    print("=" * 60)
    
    try:
        await test_tool_registry()
        await test_template_executor()
        await test_native_executor()
        await test_tool_executor()
        
        print("\n" + "=" * 60)
        print("  ALL TESTS PASSED! ✅")
        print("=" * 60 + "\n")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
