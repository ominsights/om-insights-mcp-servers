"""
Domain Tools
============

Tools specific to business domains (food_beverage, retail, healthcare, etc.)
These are Layer 2 tools - enabled for all businesses in a domain.

Structure:
    domains/
    ├── food_beverage/    # Restaurants, cafes, bars, etc.
    ├── retail/           # Shops, stores, e-commerce
    ├── healthcare/       # Clinics, hospitals, pharmacies
    └── services/         # Salons, gyms, professional services
"""

# Import domain modules to trigger registration
from mcp_server.tools.domains import \
	food_beverage  # noqa: F401  # from mcp_server.tools.domains import retail  # noqa: F401 (future)
# from mcp_server.tools.domains import healthcare  # noqa: F401 (future)