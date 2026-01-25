"""
SSM Tool Layer Setup Script
===========================

Initialize SSM Parameter Store with tool layer configurations.
Run this once to set up the tool layers in SSM.

Usage:
    python scripts/setup_ssm_tools.py [--profile PROFILE] [--region REGION]
    
    # Dry run (show what would be created)
    python scripts/setup_ssm_tools.py --dry-run
    
    # Use specific AWS profile
    python scripts/setup_ssm_tools.py --profile my-profile
"""

import argparse
import json
import boto3
from typing import Dict, List


# =============================================================================
# TOOL LAYER DEFINITIONS
# =============================================================================

TOOL_LAYERS: Dict[str, List[str]] = {
    # Universal tools (all businesses)
    "/context-engine/tools/universal": [
        "get_business_info",
        "search_faqs",
        "get_policies",
        "get_promotions",
        "get_available_tools",
    ],
    
    # Food & Beverage domain
    "/context-engine/tools/food_beverage": [
        "search_menu",
        "dietary_filter",
    ],
    
    # F&B Subdomains
    "/context-engine/tools/food_beverage/cafe": [
        "wifi_info",
        "loyalty_points",
    ],
    "/context-engine/tools/food_beverage/restaurant": [
        "reservations",
        "table_status",
        "wait_time",
    ],
    "/context-engine/tools/food_beverage/cloud_kitchen": [
        "delivery_tracking",
        "kitchen_status",
        "order_eta",
    ],
    "/context-engine/tools/food_beverage/bar": [
        "happy_hour_deals",
        "age_verification",
    ],
    
    # Retail domain
    "/context-engine/tools/retail": [
        "search_products",
        "check_inventory",
        "price_check",
    ],
    
    # Retail Subdomains
    "/context-engine/tools/retail/fashion": [
        "size_guide",
        "style_recommendations",
        "outfit_builder",
    ],
    "/context-engine/tools/retail/electronics": [
        "spec_comparison",
        "warranty_info",
    ],
    "/context-engine/tools/retail/grocery": [
        "recipe_suggestions",
        "nutritional_info",
    ],
    
    # Healthcare domain
    "/context-engine/tools/healthcare": [
        "book_appointment",
        "check_availability",
        "doctor_info",
    ],
    
    # Healthcare Subdomains
    "/context-engine/tools/healthcare/clinic": [
        "check_symptoms",
        "prescription_refill",
    ],
    "/context-engine/tools/healthcare/pharmacy": [
        "drug_interactions",
        "generic_alternatives",
    ],
}


# =============================================================================
# SETUP FUNCTIONS
# =============================================================================

def create_ssm_client(profile: str = None, region: str = "us-east-1"):
    """Create SSM client with optional profile"""
    if profile:
        session = boto3.Session(profile_name=profile)
        return session.client("ssm", region_name=region)
    return boto3.client("ssm", region_name=region)


def setup_tool_layers(ssm_client, dry_run: bool = False):
    """Create all tool layer parameters in SSM"""
    print(f"\n{'='*60}")
    print("  Setting up SSM Tool Layers")
    print(f"{'='*60}\n")
    
    created = 0
    failed = 0
    
    for path, tools in TOOL_LAYERS.items():
        value = json.dumps(tools)
        
        if dry_run:
            print(f"[DRY RUN] Would create: {path}")
            print(f"          Value: {value}\n")
            created += 1
            continue
        
        try:
            ssm_client.put_parameter(
                Name=path,
                Value=value,
                Type="String",
                Overwrite=True,
                Description=f"Tool layer: {path.split('/')[-1]}",
                Tags=[
                    {"Key": "Application", "Value": "context-engine"},
                    {"Key": "Type", "Value": "tool-layer"},
                ]
            )
            print(f"✅ Created: {path} ({len(tools)} tools)")
            created += 1
        except Exception as e:
            print(f"❌ Failed: {path} - {e}")
            failed += 1
    
    print(f"\n{'='*60}")
    print(f"  Summary: {created} created, {failed} failed")
    print(f"{'='*60}\n")
    
    return created, failed


def list_tool_layers(ssm_client):
    """List all existing tool layer parameters"""
    print(f"\n{'='*60}")
    print("  Existing SSM Tool Layers")
    print(f"{'='*60}\n")
    
    try:
        paginator = ssm_client.get_paginator("get_parameters_by_path")
        
        for page in paginator.paginate(
            Path="/context-engine/tools/",
            Recursive=True,
            WithDecryption=False
        ):
            for param in page.get("Parameters", []):
                name = param["Name"]
                value = param["Value"]
                try:
                    tools = json.loads(value)
                    print(f"📁 {name}")
                    print(f"   Tools: {', '.join(tools)}\n")
                except json.JSONDecodeError:
                    print(f"📁 {name}")
                    print(f"   Value: {value} (not JSON)\n")
    
    except Exception as e:
        print(f"❌ Error listing parameters: {e}")


def delete_tool_layers(ssm_client, dry_run: bool = False):
    """Delete all tool layer parameters"""
    print(f"\n{'='*60}")
    print("  Deleting SSM Tool Layers")
    print(f"{'='*60}\n")
    
    deleted = 0
    
    try:
        paginator = ssm_client.get_paginator("get_parameters_by_path")
        
        for page in paginator.paginate(
            Path="/context-engine/tools/",
            Recursive=True
        ):
            for param in page.get("Parameters", []):
                name = param["Name"]
                
                if dry_run:
                    print(f"[DRY RUN] Would delete: {name}")
                    deleted += 1
                    continue
                
                try:
                    ssm_client.delete_parameter(Name=name)
                    print(f"🗑️  Deleted: {name}")
                    deleted += 1
                except Exception as e:
                    print(f"❌ Failed to delete {name}: {e}")
    
    except Exception as e:
        print(f"❌ Error: {e}")
    
    print(f"\n  Total deleted: {deleted}\n")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Setup SSM Tool Layers")
    parser.add_argument("--profile", help="AWS profile name")
    parser.add_argument("--region", default="us-east-1", help="AWS region")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    parser.add_argument("--list", action="store_true", help="List existing layers")
    parser.add_argument("--delete", action="store_true", help="Delete all layers")
    
    args = parser.parse_args()
    
    ssm_client = create_ssm_client(args.profile, args.region)
    
    if args.list:
        list_tool_layers(ssm_client)
    elif args.delete:
        delete_tool_layers(ssm_client, args.dry_run)
    else:
        setup_tool_layers(ssm_client, args.dry_run)


if __name__ == "__main__":
    main()
