"""
Domain Registry
Defines all supported business domains, their data schemas, and available tools.
New domains are added here - tools automatically become available for all businesses in that domain.

Design Principles:
- Domain-Driven: Tools organized by business domain
- Configuration Over Code: Business differences handled via config
- Flexible Data Sources: Support MongoDB, external APIs, files, custom DBs
- Zero-Code Onboarding: New businesses in same domain = no code changes
"""

from typing import Dict, List, Any
from enum import Enum


class DataSourceType(str, Enum):
    """Supported data source types for business data"""
    MONGODB = "mongodb"           # Data stored in our MongoDB
    EXTERNAL_API = "external_api" # Business has their own API
    FILE_UPLOAD = "file_upload"   # CSV/JSON/Excel uploaded to S3/storage
    EXTERNAL_DB = "external_db"   # Business has their own database
    GOOGLE_SHEETS = "google_sheets"  # Data in Google Sheets
    AIRTABLE = "airtable"         # Data in Airtable
    CUSTOM = "custom"             # Custom data connector


class MenuStructure(str, Enum):
    """Menu data structure variations"""
    NESTED_BY_CATEGORY = "nested_by_category"  # {coffee: [...], food: [...]}
    FLAT_LIST = "flat_list"                     # [{name, category, price}, ...]
    HIERARCHICAL = "hierarchical"               # Categories with subcategories


class InventoryStructure(str, Enum):
    """Inventory data structure variations"""
    SKU_BASED = "sku_based"           # Products with SKU codes
    SIMPLE_COUNT = "simple_count"     # Just item name and quantity
    VARIANT_BASED = "variant_based"   # Products with size/color variants


class AvailabilityStructure(str, Enum):
    """Availability/scheduling data structure variations"""
    CALENDAR_SLOTS = "calendar_slots"     # Time slots per day
    OPEN_HOURS = "open_hours"             # Just open/close times
    APPOINTMENT_BASED = "appointment_based"  # Bookable appointments


# =============================================================================
# DOMAIN DEFINITIONS
# =============================================================================

DOMAIN_REGISTRY: Dict[str, Dict[str, Any]] = {
    
    # =========================================================================
    # FOOD & BEVERAGE DOMAIN
    # =========================================================================
    "food_beverage": {
        "display_name": "Food & Beverage",
        "description": "Restaurants, Cafes, Bars, Food Trucks, Cloud Kitchens",
        "subdomains": ["restaurant", "cafe", "bar", "food_truck", "cloud_kitchen", "bakery"],
        
        # Data schema expectations for this domain
        "data_schema": {
            "menu": {
                "required": True,
                "supported_structures": [
                    MenuStructure.NESTED_BY_CATEGORY,
                    MenuStructure.FLAT_LIST,
                    MenuStructure.HIERARCHICAL
                ],
                "default_structure": MenuStructure.NESTED_BY_CATEGORY,
                "fields": {
                    "required": ["name", "price"],
                    "optional": ["description", "category", "dietary_info", "available", "image_url", "preparation_time"]
                }
            },
            "business_info": {
                "required": True,
                "fields": {
                    "required": ["business_name", "location"],
                    "optional": ["contact", "operating_hours", "amenities", "payment_methods", "seating_capacity"]
                }
            },
            "faqs": {"required": False},
            "policies": {"required": False},
            "promotions": {"required": False},
            "reservations": {"required": False}
        },
        
        # Tools available for this domain
        "tools": [
            {
                "name": "search_menu",
                "description": "Search menu items by name, category, price, dietary restrictions",
                "required_data": ["menu"]
            },
            {
                "name": "get_business_info",
                "description": "Get business location, hours, contact, amenities",
                "required_data": ["business_info"]
            },
            {
                "name": "search_faqs",
                "description": "Search frequently asked questions",
                "required_data": ["faqs"]
            },
            {
                "name": "get_policies",
                "description": "Get business policies (refund, cancellation, etc.)",
                "required_data": ["policies"]
            },
            {
                "name": "get_promotions",
                "description": "Get current promotions and offers",
                "required_data": ["promotions"]
            }
        ],
        
        # Domain-specific configurations
        "config_options": {
            "currency": {"default": "INR", "options": ["INR", "USD", "EUR", "GBP"]},
            "price_display": {"default": "with_symbol", "options": ["with_symbol", "numeric_only"]},
            "dietary_labels": {"default": ["vegan", "vegetarian", "gluten_free", "dairy_free"]},
            "supports_delivery": {"default": False, "type": "boolean"},
            "supports_reservation": {"default": False, "type": "boolean"}
        }
    },
    
    # =========================================================================
    # RETAIL DOMAIN
    # =========================================================================
    "retail": {
        "display_name": "Retail",
        "description": "Clothing, Electronics, Grocery, Bookstores, General Stores",
        "subdomains": ["clothing", "electronics", "grocery", "bookstore", "general", "pharmacy"],
        
        "data_schema": {
            "products": {
                "required": True,
                "supported_structures": [
                    InventoryStructure.SKU_BASED,
                    InventoryStructure.SIMPLE_COUNT,
                    InventoryStructure.VARIANT_BASED
                ],
                "default_structure": InventoryStructure.SKU_BASED,
                "fields": {
                    "required": ["name", "price"],
                    "optional": ["sku", "category", "brand", "description", "in_stock", "quantity", "variants", "image_url"]
                }
            },
            "business_info": {
                "required": True,
                "fields": {
                    "required": ["business_name", "location"],
                    "optional": ["contact", "operating_hours", "payment_methods", "delivery_options"]
                }
            },
            "faqs": {"required": False},
            "policies": {"required": False},
            "promotions": {"required": False}
        },
        
        "tools": [
            {
                "name": "search_products",
                "description": "Search products by name, category, brand, price range",
                "required_data": ["products"]
            },
            {
                "name": "check_inventory",
                "description": "Check product availability and stock levels",
                "required_data": ["products"]
            },
            {
                "name": "get_business_info",
                "description": "Get store location, hours, contact info",
                "required_data": ["business_info"]
            },
            {
                "name": "search_faqs",
                "description": "Search frequently asked questions",
                "required_data": ["faqs"]
            },
            {
                "name": "get_policies",
                "description": "Get store policies (return, exchange, warranty)",
                "required_data": ["policies"]
            },
            {
                "name": "get_promotions",
                "description": "Get current sales and promotions",
                "required_data": ["promotions"]
            }
        ],
        
        "config_options": {
            "currency": {"default": "INR", "options": ["INR", "USD", "EUR", "GBP"]},
            "inventory_tracking": {"default": True, "type": "boolean"},
            "supports_delivery": {"default": True, "type": "boolean"},
            "supports_pickup": {"default": True, "type": "boolean"}
        }
    },
    
    # =========================================================================
    # SERVICES DOMAIN
    # =========================================================================
    "services": {
        "display_name": "Services",
        "description": "Salons, Spas, Repair Services, Consultants, Tutors",
        "subdomains": ["salon", "spa", "repair", "consultant", "tutor", "fitness", "cleaning"],
        
        "data_schema": {
            "services": {
                "required": True,
                "supported_structures": [
                    AvailabilityStructure.APPOINTMENT_BASED,
                    AvailabilityStructure.OPEN_HOURS
                ],
                "default_structure": AvailabilityStructure.APPOINTMENT_BASED,
                "fields": {
                    "required": ["name", "price"],
                    "optional": ["description", "duration", "category", "staff_required", "image_url"]
                }
            },
            "staff": {
                "required": False,
                "fields": {
                    "required": ["name"],
                    "optional": ["specialization", "experience", "availability", "image_url", "rating"]
                }
            },
            "availability": {
                "required": False,
                "fields": {
                    "required": ["date", "slots"],
                    "optional": ["staff_id", "service_id"]
                }
            },
            "business_info": {
                "required": True,
                "fields": {
                    "required": ["business_name", "location"],
                    "optional": ["contact", "operating_hours", "amenities"]
                }
            },
            "faqs": {"required": False},
            "policies": {"required": False},
            "promotions": {"required": False}
        },
        
        "tools": [
            {
                "name": "search_services",
                "description": "Search available services by name, category, price",
                "required_data": ["services"]
            },
            {
                "name": "check_availability",
                "description": "Check service availability for specific dates",
                "required_data": ["availability"]
            },
            {
                "name": "get_staff_info",
                "description": "Get information about staff/professionals",
                "required_data": ["staff"]
            },
            {
                "name": "get_business_info",
                "description": "Get business location, hours, contact",
                "required_data": ["business_info"]
            },
            {
                "name": "search_faqs",
                "description": "Search frequently asked questions",
                "required_data": ["faqs"]
            },
            {
                "name": "get_policies",
                "description": "Get business policies",
                "required_data": ["policies"]
            },
            {
                "name": "get_promotions",
                "description": "Get current offers and packages",
                "required_data": ["promotions"]
            }
        ],
        
        "config_options": {
            "currency": {"default": "INR", "options": ["INR", "USD", "EUR", "GBP"]},
            "booking_enabled": {"default": True, "type": "boolean"},
            "advance_booking_days": {"default": 30, "type": "integer"},
            "cancellation_hours": {"default": 24, "type": "integer"}
        }
    },
    
    # =========================================================================
    # HEALTHCARE DOMAIN (Future)
    # =========================================================================
    "healthcare": {
        "display_name": "Healthcare",
        "description": "Clinics, Hospitals, Diagnostic Centers, Pharmacies",
        "subdomains": ["clinic", "hospital", "diagnostic", "pharmacy", "dental", "optical"],
        
        "data_schema": {
            "services": {
                "required": True,
                "fields": {
                    "required": ["name", "price"],
                    "optional": ["description", "duration", "department", "preparation_required"]
                }
            },
            "doctors": {
                "required": False,
                "fields": {
                    "required": ["name", "specialization"],
                    "optional": ["qualification", "experience", "availability", "consultation_fee", "image_url"]
                }
            },
            "business_info": {"required": True},
            "faqs": {"required": False},
            "policies": {"required": False}
        },
        
        "tools": [
            {"name": "search_services", "description": "Search medical services/tests", "required_data": ["services"]},
            {"name": "find_doctors", "description": "Find doctors by specialization", "required_data": ["doctors"]},
            {"name": "check_availability", "description": "Check appointment availability", "required_data": ["availability"]},
            {"name": "get_business_info", "description": "Get clinic/hospital info", "required_data": ["business_info"]},
            {"name": "search_faqs", "description": "Search FAQs", "required_data": ["faqs"]}
        ],
        
        "config_options": {
            "currency": {"default": "INR"},
            "appointment_enabled": {"default": True, "type": "boolean"},
            "emergency_contact": {"default": None, "type": "string"}
        }
    }
}


# =============================================================================
# COMMON TOOLS (Available across all domains)
# =============================================================================

COMMON_TOOLS = [
    {
        "name": "get_business_info",
        "description": "Get business location, hours, contact information",
        "required_data": ["business_info"]
    },
    {
        "name": "search_faqs",
        "description": "Search frequently asked questions",
        "required_data": ["faqs"]
    },
    {
        "name": "get_policies",
        "description": "Get business policies",
        "required_data": ["policies"]
    },
    {
        "name": "get_promotions",
        "description": "Get current promotions and offers",
        "required_data": ["promotions"]
    }
]


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_domain(domain_id: str) -> Dict[str, Any]:
    """Get domain configuration by ID"""
    if domain_id not in DOMAIN_REGISTRY:
        raise ValueError(f"Unknown domain: {domain_id}")
    return DOMAIN_REGISTRY[domain_id]


def get_domain_tools(domain_id: str) -> List[Dict[str, Any]]:
    """Get all tools available for a domain"""
    domain = get_domain(domain_id)
    return domain.get("tools", [])


def get_all_domains() -> Dict[str, Dict[str, Any]]:
    """Get all registered domains"""
    return DOMAIN_REGISTRY


def is_valid_subdomain(domain_id: str, subdomain: str) -> bool:
    """Check if subdomain is valid for a domain"""
    domain = get_domain(domain_id)
    return subdomain in domain.get("subdomains", [])


def get_required_data_for_tool(domain_id: str, tool_name: str) -> List[str]:
    """Get required data collections for a specific tool"""
    domain = get_domain(domain_id)
    for tool in domain.get("tools", []):
        if tool["name"] == tool_name:
            return tool.get("required_data", [])
    return []


def get_domain_config_defaults(domain_id: str) -> Dict[str, Any]:
    """Get default configuration values for a domain"""
    domain = get_domain(domain_id)
    config_options = domain.get("config_options", {})
    return {key: value.get("default") for key, value in config_options.items()}
