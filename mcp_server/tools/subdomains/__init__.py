"""
Subdomain Tools
===============

Tools specific to business subdomains (cafe, restaurant, fashion, etc.)
These are Layer 3 tools - enabled for businesses in a specific subdomain.

Structure:
    subdomains/
    ├── food_beverage/
    │   ├── cafe/         # wifi_info, loyalty_points
    │   ├── restaurant/   # reservations, table_status
    │   └── cloud_kitchen/ # delivery_tracking, kitchen_status
    ├── retail/
    │   └── fashion/      # size_guide, style_recommendations
    └── healthcare/
        └── clinic/       # doctor_availability
"""

# Import subdomain modules to trigger registration
from mcp_server.tools.subdomains import \
	food_beverage  # noqa: F401  # from mcp_server.tools.subdomains import retail  # noqa: F401 (future)