# Custom Business Tools

This folder contains tools that are specific to individual businesses.

## When to Create a Custom Tool

Create a custom tool when:

- A business needs functionality not covered by universal/domain/subdomain tools
- The tool is unique to that business's operations
- The business has a special integration (e.g., their own loyalty system)

## How to Create a Custom Tool

### 1. Create the Tool File

Name format: `{business_short_id}_{tool_name}.py`

Example: `drunken_monkey_smoothie_builder.py`

```python
"""
Smoothie Builder Tool
=====================

Custom tool for Drunken Monkey to build custom smoothies.

Layer: custom
Enabled for: drunken_monkey_* businesses only
"""

from pydantic import BaseModel, Field
from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer


class SmoothieBuilderInput(BaseModel):
    business_id: str = Field(description="Business identifier")
    base: str = Field(description="Smoothie base (milk, yogurt, juice)")
    fruits: list[str] = Field(description="List of fruits")
    add_ons: list[str] = Field(default=[], description="Add-ons (protein, honey)")


class SmoothieBuilderOutput(BaseModel):
    name: str
    ingredients: list[str]
    price: float
    calories: int


@register_tool
class SmoothieBuilderTool(BaseTool):
    name = "smoothie_builder"
    description = "Build a custom smoothie with your choice of ingredients"

    @property
    def input_model(self):
        return SmoothieBuilderInput

    @property
    def output_model(self):
        return SmoothieBuilderOutput

    async def execute(self, business_id: str, base: str, fruits: list, add_ons: list = None):
        # Custom logic here
        ...


# Register metadata
register_tool_metadata(
    name="smoothie_builder",
    description="Build a custom smoothie",
    layer=ToolLayer.CUSTOM,
    layer_path="custom/drunken_monkey",
    module_path="mcp_server.tools.custom.drunken_monkey_smoothie_builder",
    business_id="drunken_monkey_*",  # Wildcard for all DM locations
    tags=["smoothie", "custom", "builder"]
)
```

### 2. Enable for the Business

Add the tool to the business's `custom_tools` list:

```python
BusinessRegistry.update_business("drunken_monkey_hyd_001", {
    "custom_tools": ["smoothie_builder"]
})
```

Or via MongoDB:

```javascript
db.business_registry.updateOne(
    { _id: "drunken_monkey_hyd_001" },
    { $push: { custom_tools: "smoothie_builder" } }
)
```

### 3. Register the MCP Wrapper

Add the tool to `mcp_wrappers.py`:

```python
@mcp.tool()
async def smoothie_builder(
    business_id: str = Field(description="Business identifier"),
    base: str = Field(description="Smoothie base"),
    fruits: list = Field(description="List of fruits"),
    add_ons: list = Field(default=[], description="Add-ons"),
):
    """Build a custom smoothie with your choice of ingredients."""
    is_allowed, error = await check_tool_access(business_id, "smoothie_builder")
    if not is_allowed:
        return {"error": error}
    return await tools["smoothie_builder"].execute(
        business_id=business_id, base=base, fruits=fruits, add_ons=add_ons
    )
```

## Tool Naming Convention

- Use snake_case
- Prefix with business identifier for clarity
- Be descriptive: `drunken_monkey_smoothie_builder` not `dm_sb`

## Access Control

Custom tools are automatically filtered by the access control middleware.
Only businesses with the tool in their `custom_tools` list can use it.
