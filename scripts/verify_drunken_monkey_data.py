#!/usr/bin/env python3
"""
Verify Drunken Monkey data in MongoDB.
"""

from pymongo import MongoClient
import json

MONGO_URI = "mongodb+srv://ominsights1:xIbYfjmt4lvQebmP@ominsightscluster1.x9cy7ib.mongodb.net/"
DB_NAME = "summarization"

def verify_data():
    """Verify all inserted data."""
    print("=" * 60)
    print("Drunken Monkey Data Verification")
    print("=" * 60)
    print()
    
    client = MongoClient(MONGO_URI, tlsAllowInvalidCertificates=True)
    db = client[DB_NAME]
    
    # Check business data
    print("1. Business Data:")
    print("-" * 60)
    business = db.business_data.find_one({"_id": "drunken_monkey_hyd_001"})
    if business:
        print(f"✅ Business: {business['business_name']}")
        print(f"   Location: {business['location']['address']}")
        print(f"   Phone: {business['contact']['phone']}")
        print(f"   Menu Categories:")
        print(f"     - Coffee: {len(business['menu']['coffee'])} items")
        for coffee in business['menu']['coffee']:
            print(f"       • {coffee['name']} - ₹{coffee['price']}")
        print(f"     - Food: {len(business['menu']['food'])} items")
        for food in business['menu']['food']:
            print(f"       • {food['name']} - ₹{food['price']}")
        print(f"     - Smoothies: {len(business['menu']['smoothies'])} items")
        for smoothie in business['menu']['smoothies']:
            print(f"       • {smoothie['name']} - ₹{smoothie['price']}")
    else:
        print("❌ Business data not found!")
    print()
    
    # Check FAQs
    print("2. FAQs:")
    print("-" * 60)
    faqs = db.static_resources.find_one({"_id": "drunken_monkey_faqs"})
    if faqs:
        print(f"✅ Total FAQs: {len(faqs['content'])}")
        for i, faq in enumerate(faqs['content'], 1):
            print(f"   {i}. Q: {faq['question']}")
            print(f"      A: {faq['answer'][:60]}...")
    else:
        print("❌ FAQs not found!")
    print()
    
    # Check Policies
    print("3. Policies:")
    print("-" * 60)
    policies = db.static_resources.find_one({"_id": "drunken_monkey_policies"})
    if policies:
        print(f"✅ Policies found:")
        for policy_name, policy_text in policies['content'].items():
            print(f"   • {policy_name}: {policy_text[:60]}...")
    else:
        print("❌ Policies not found!")
    print()
    
    # Check Promotions
    print("4. Promotions:")
    print("-" * 60)
    promotions = db.static_resources.find_one({"_id": "drunken_monkey_promotions"})
    if promotions:
        print(f"✅ Total Promotions: {len(promotions['content'])}")
        for promo in promotions['content']:
            print(f"   • {promo['title']}: {promo['description']}")
            print(f"     Valid: {promo['valid_from']} to {promo['valid_until']}")
    else:
        print("❌ Promotions not found!")
    print()
    
    print("=" * 60)
    print("✅ Verification Complete!")
    print("=" * 60)
    
    client.close()

if __name__ == "__main__":
    verify_data()
