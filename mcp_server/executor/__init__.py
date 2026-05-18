"""Tool execution domain.

Import concrete executors, protocols, handlers, and resolvers from their
defining modules. This package init stays lightweight so protocol imports do
not pull concrete runtime dependencies into future service-split boundaries.
"""
