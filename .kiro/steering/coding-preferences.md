# Coding Preferences & Style Guide

## Code Formatting

- **Always format files after editing** using IDE formatter (Option + ⌘ + Shift + L on macOS)
- Keep consistent formatting across all files
- Don't change formatting of code you're not modifying

## Change Philosophy

- **Minimal changes only** - Only modify what's necessary for the task
- Don't reformat existing code unless it's part of the change
- Don't change comments unless they're misleading or incorrect
- Keep existing code structure when possible
- Goal: Diffs should show only the actual changes, not formatting noise

## Naming Conventions

- **Business-centric naming** - Use domain terms, not technical jargon
- Avoid internal project names in code (e.g., "pivot" is internal discussion, not a business concept)
- Names should reflect what the code does for the business, not how it works technically
- **Vertical-agnostic design** - The platform supports multiple verticals (legal, CA, consulting, etc.)
    - Don't hardcode vertical-specific logic in core code
    - Verticals are data attributes, not code branches
    - Tools are tagged with `vertical` field, filtered at runtime
- Examples:
    - ✅ `domain`, `tier`, `tool_gateway`, `vertical` (as a data field)
    - ❌ `pivot`, `legal_tools`, `ca_specific_handler`

## Model Organization

- **All data models go in the `models/` folder**
- Don't define dataclasses or Pydantic models inline in service files
- Export models from `models/__init__.py`
- Tool definitions are not complete until their runtime contract metadata is clear: `provides`, `requires`, `side_effect`, `implementation_type`, and `output_schema` are part of production behavior, not optional decoration

## Interface Design

- **Protocol classes define contracts** - Update interfaces when adding new methods
- Keep interfaces minimal - only what's needed
- Use `TYPE_CHECKING` imports to avoid circular dependencies

## Error Handling

- Don't over-engineer fallbacks unless there's a real need
- Simple, clear error messages
- Log errors with context (business_id, session_id, etc.)

## Caching Strategy

- **Single source of truth** - Cache at the data source, not at every layer
- If server has caching, don't duplicate in client
- Prefer simplicity over premature optimization

## Code Quality

- **100% confidence before committing** - No P0/P1 bugs in production
- Run diagnostics on all changed files
- Think through edge cases before implementing
- No compilation errors, no missing imports

## Documentation

- Comments should explain "why", not "what"
- Don't add verbose comments for obvious code
- Keep docstrings concise and useful

## Testing Philosophy

- Cold-path tools (0 or very low executions) need explicit validation; do not assume hot-path coverage tells you they work
- When a change touches retrieval, tool contracts, or async execution, verify the real downstream effect (tool result shape, execution log, sink collection), not just that the code path compiles
- Focus on making the code correct first, then prove the runtime contract actually holds
