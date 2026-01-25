#!/usr/bin/env python3
"""
Register Drunken Monkey in the Business Registry.
This demonstrates how to onboard a new business.
"""

import sys
sys.path.insert(0, ".")

from datetime import datetime
from mcp_server.infrastructure.database import get_db
from mcp_server.registry.domain_registry import DataSourceType


def register_drunken_monkey():
    """Register Drunken Monkey coffee shop in the business registry"""
    
    print("=" * 60)
    print("Registering Drunken Monkey in Business Registry")
    print("=" * 60)
    
    db = get_db()
    
    # Business configuration
    business_config = {
        "_id": "drunken_monkey_hyd_001",
        "business_name": "Drunken Monkey",
        "domain": "food_beverage",
        "subdomain": "cafe",
        
        # Data source configurations
        "data_sources": {
            "business_info": {
                "source_type": DataSourceType.MONGODB,
                "collection": "business_data",
                "id_field": "_id"
            },
            "menu": {
                "source_type": DataSourceType.MONGODB,
                "collection": "business_data",
                "id_field": "_id",
                "nested_path": "menu"
            },
            "faqs": {
                "source_type": DataSourceType.MONGODB,
                "collection": "static_resources",
                "id_pattern": "drunken_monkey_faqs"
            },
            "policies": {
                "source_type": DataSourceType.MONGODB,
                "collection": "static_resources",
                "id_pattern": "drunken_monkey_policies"
            },
            "promotions": {
                "source_type": DataSourceType.MONGODB,
                "collection": "static_resources",
                "id_pattern": "drunken_monkey_promotions"
            }
        },
        
        # Enabled tools
        "enabled_tools": [
            "search_menu",
            "get_business_info",
            "search_faqs",
            "get_policies",
            "get_promotions"
        ],
        
        # Domain-specific configuration
        "config": {
            "currency": "INR",
            "price_display": "with_symbol",
            "dietary_labels": ["vegan", "vegetarian", "gluten_free"],
            "supports_delivery": True,
            "supports_reservation": False
        },
        
        # Data structure hints
        "data_structures": {
            "menu": "nested_by_category"  # {coffee: [...], food: [...]}
        },
        
        # Field mappings (if business uses different field names)
        "field_mappings": {},
        
        # Business metadata
        "location": {
            "address": "Road No. 12, Banjara Hills, Hyderabad, Telangana 500034",
            "city": "Hyderabad",
            "state": "Telangana",
            "country": "India",
            "pincode": "500034"
        },
        "contact": {
            "phone": "+91 40 2354 7890",
            "email": "hello@drunkenmonkey.in",
            "website": "https://drunkenmonkey.in"
        },
        "timezone": "Asia/Kolkata",
        "currency": "INR",
        
        # Status
        "is_active": True,
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat()
    }
    
    # Check if already exists
    existing = db.business_registry.find_one({"_id": business_config["_id"]})
    
    if existing:
        print(f"⚠️  Business {business_config['_id']} already exists. Updating...")
        db.business_registry.replace_one(
            {"_id": business_config["_id"]},
            business_config
        )
        print(f"✅ Updated business: {business_config['business_name']}")
    else:
        db.business_registry.insert_one(business_config)
        print(f"✅ Registered business: {business_config['business_name']}")
    
    # Print summary
    print()
    print("Business Details:")
    print(f"  ID: {business_config['_id']}")
    print(f"  Name: {business_config['business_name']}")
    print(f"  Domain: {business_config['domain']}")
    print(f"  Subdomain: {business_config['subdomain']}")
    print(f"  Location: {business_config['location']['city']}")
    print()
    print("Enabled Tools:")
    for tool in business_config['enabled_tools']:
        print(f"  ✅ {tool}")
    print()
    print("Data Sources:")
    for data_type, source in business_config['data_sources'].items():
        print(f"  📦 {data_type}: {source['source_type']} ({source.get('collection', 'N/A')})")
    
    print()
    print("=" * 60)
    print("✅ Registration Complete!")
    print("=" * 60)
    
    return business_config


def verify_registration():
    """Verify the business was registered correctly"""
    
    print()
    print("Verifying Registration...")
    print("-" * 60)
    
    db = get_db()
    
    # Check business registry
    business = db.business_registry.find_one({"_id": "drunken_monkey_hyd_001"})
    
    if business:
        print(f"✅ Found in business_registry: {business['business_name']}")
        print(f"   Domain: {business['domain']}")
        print(f"   Active: {business['is_active']}")
        print(f"   Tools: {len(business['enabled_tools'])} enabled")
    else:
        print("❌ Not found in business_registry!")
    
    # Check business data
    business_data = db.business_data.find_one({"_id": "drunken_monkey_hyd_001"})
    if business_data:
        menu = business_data.get("menu", {})
        total_items = sum(len(items) for items in menu.values())
        print(f"✅ Found business_data: {total_items} menu items")
    else:
        print("❌ No business_data found!")
    
    # Check static resources
    faqs = db.static_resources.find_one({"_id": "drunken_monkey_faqs"})
    policies = db.static_resources.find_one({"_id": "drunken_monkey_policies"})
    promotions = db.static_resources.find_one({"_id": "drunken_monkey_promotions"})
    
    print(f"✅ FAQs: {'Found' if faqs else 'Not found'}")
    print(f"✅ Policies: {'Found' if policies else 'Not found'}")
    print(f"✅ Promotions: {'Found' if promotions else 'Not found'}")


if __name__ == "__main__":
    register_drunken_monkey()
    verify_registration()
