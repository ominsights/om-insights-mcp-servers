"""
Custom Business Tools
=====================

Business-specific tools that are unique to individual businesses.
These are Layer 4 tools - enabled only for specific businesses.

How to add a custom tool:
1. Create a new file: custom/{business_id}_{tool_name}.py
2. Implement the tool using BaseTool
3. Register with ToolLayer.CUSTOM and business_id
4. Add tool name to business's custom_tools list in database

Example:
    custom/drunken_monkey_smoothie_builder.py
"""

# Custom tools are loaded dynamically based on business configuration
# No static imports here - tools are registered when their modules are imported

# To enable a custom tool for a business:
# 1. Create the tool file in this folder
# 2. Import it in the business-specific initialization
# 3. Or use dynamic loading based on business config
