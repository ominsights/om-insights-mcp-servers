"""MCP Server runtime package.

MCP owns executable tool contracts, tool catalog metadata, retrieval enforcement,
template/native tool execution, and provider adapters. Context Engine selects
and orchestrates tools through MCP contracts; MCP must not import CE internals
or infer trusted business scope outside the request/corpus boundaries it is
given.
"""
