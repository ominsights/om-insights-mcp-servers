"""
Data Adapter (Main Interface)
=============================

Main interface for tools to fetch data from any source.
This is the ONLY class tools should import and use.

Features:
- Source-agnostic data fetching
- Automatic adapter selection
- Caching layer
- Field mapping/normalization

Usage:
    from mcp_server.adapters import DataAdapter
    
    # Fetch menu items (works regardless of data source)
    menu = await DataAdapter.get_menu("business_123")
    
    # Fetch with filters
    menu = await DataAdapter.get_menu("business_123", {"category": "coffee"})
"""

from typing import Dict, List, Any, Optional

from mcp_server.adapters.base import AdapterConfig
from mcp_server.adapters.cache import DataCache
from mcp_server.adapters.factory import AdapterFactory
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.registry.domain_registry import DataSourceType


class DataAdapter:
    """
    Main data adapter used by tools.
    
    Responsibilities:
    1. Look up business configuration
    2. Select appropriate adapter based on data source
    3. Fetch data with caching
    4. Apply field mappings for normalization
    
    This class provides convenience methods for common data types:
    - get_menu() - Food & Beverage
    - get_products() - Retail
    - get_services() - Services
    - get_faqs() - Universal
    - get_policies() - Universal
    - get_promotions() - Universal
    - get_business_info() - Universal
    """
    
    # ==========================================================================
    # CORE METHOD
    # ==========================================================================
    
    @classmethod
    async def get_data(
        cls,
        business_id: str,
        data_type: str,
        filters: Optional[Dict] = None,
        use_cache: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get data for a business (main method).
        
        This is the core method that all convenience methods use.
        Tools can also call this directly for custom data types.
        
        Args:
            business_id: The business identifier
            data_type: Type of data (menu, faqs, policies, etc.)
            filters: Optional filters to apply
            use_cache: Whether to use cached data (default: True)
        
        Returns:
            List of data items as dictionaries
        """
        # Step 1: Check cache
        if use_cache:
            cached = DataCache.get(business_id, data_type, filters)
            if cached is not None:
                return cached
        
        # Step 2: Get business configuration
        business_config = BusinessRegistry.get_business(business_id)
        if not business_config:
            return []
        
        # Step 3: Get data source configuration
        source_config = business_config.data_sources.get(data_type)
        if not source_config:
            return []
        
        # Step 4: Get appropriate adapter
        source_type = source_config.get("source_type", DataSourceType.MONGODB)
        adapter = AdapterFactory.get_adapter(source_type)
        
        # Step 5: Build adapter config
        config = AdapterConfig(
            business_id=business_id,
            data_type=data_type,
            source_config=source_config,
            filters=filters
        )
        
        # Step 6: Fetch data
        data = await adapter.fetch_data(config, business_config)
        
        # Step 7: Apply field mappings if configured
        field_mapping = business_config.field_mappings.get(data_type, {})
        if field_mapping:
            data = cls._apply_field_mapping(data, field_mapping)
        
        # Step 8: Cache the result
        if use_cache:
            DataCache.set(business_id, data_type, data, params=filters)
        
        return data
    
    # ==========================================================================
    # CONVENIENCE METHODS - Food & Beverage Domain
    # ==========================================================================
    
    @classmethod
    async def get_menu(
        cls,
        business_id: str,
        filters: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """Get menu items for a Food & Beverage business."""
        return await cls.get_data(business_id, "menu", filters)
    
    # ==========================================================================
    # CONVENIENCE METHODS - Retail Domain
    # ==========================================================================
    
    @classmethod
    async def get_products(
        cls,
        business_id: str,
        filters: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """Get products for a Retail business."""
        return await cls.get_data(business_id, "products", filters)
    
    # ==========================================================================
    # CONVENIENCE METHODS - Services Domain
    # ==========================================================================
    
    @classmethod
    async def get_services(
        cls,
        business_id: str,
        filters: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """Get services for a Services business."""
        return await cls.get_data(business_id, "services", filters)
    
    # ==========================================================================
    # CONVENIENCE METHODS - Universal (All Domains)
    # ==========================================================================
    
    @classmethod
    async def get_business_info(
        cls,
        business_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get business information (location, hours, contact, etc.)."""
        data = await cls.get_data(business_id, "business_info")
        return data[0] if data else None
    
    @classmethod
    async def get_faqs(
        cls,
        business_id: str,
        query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get FAQs with optional keyword search.
        
        Args:
            business_id: Business identifier
            query: Optional search term to filter FAQs
        
        Returns:
            List of FAQ items
        """
        faqs = await cls.get_data(business_id, "faqs")
        
        # Apply search filter if provided
        if query:
            query_lower = query.lower()
            faqs = [
                faq for faq in faqs
                if query_lower in faq.get("question", "").lower()
                or query_lower in faq.get("answer", "").lower()
            ]
        
        return faqs
    
    @classmethod
    async def get_policies(
        cls,
        business_id: str,
        policy_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get business policies.
        
        Args:
            business_id: Business identifier
            policy_type: Optional - filter by policy type (refund_policy, etc.)
        
        Returns:
            List of policy items
        """
        policies = await cls.get_data(business_id, "policies")
        
        # Convert dict format to list format if needed
        if policies and isinstance(policies[0].get("value"), str):
            # Data is in key-value format from adapter
            if policy_type:
                policies = [p for p in policies if p.get("key") == policy_type]
            return [
                {"type": p["key"], "content": p["value"]}
                for p in policies
            ]
        
        # Filter by type if specified
        if policy_type:
            policies = [p for p in policies if p.get("type") == policy_type]
        
        return policies
    
    @classmethod
    async def get_promotions(
        cls,
        business_id: str
    ) -> List[Dict[str, Any]]:
        """Get current promotions and offers."""
        return await cls.get_data(business_id, "promotions")
    
    # ==========================================================================
    # UTILITY METHODS
    # ==========================================================================
    
    @classmethod
    def _apply_field_mapping(
        cls,
        data: List[Dict],
        mapping: Dict[str, str]
    ) -> List[Dict]:
        """
        Apply field name mappings to normalize data.
        
        This allows businesses with different field names to work
        with the same tools.
        
        Args:
            data: List of data items
            mapping: Dict of {target_field: source_field}
        
        Returns:
            Data with normalized field names
        """
        mapped_data = []
        
        for item in data:
            mapped_item = {}
            
            # Apply mappings
            for target_field, source_field in mapping.items():
                if source_field in item:
                    mapped_item[target_field] = item[source_field]
            
            # Include unmapped fields
            for key, value in item.items():
                if key not in mapping.values():
                    mapped_item[key] = value
            
            mapped_data.append(mapped_item)
        
        return mapped_data
    
    @classmethod
    def invalidate_cache(
        cls,
        business_id: str,
        data_type: Optional[str] = None
    ) -> int:
        """
        Invalidate cached data for a business.
        
        Args:
            business_id: Business identifier
            data_type: Optional - invalidate only this data type
        
        Returns:
            Number of cache entries invalidated
        """
        return DataCache.invalidate(business_id, data_type)
    
    @classmethod
    def cache_stats(cls) -> Dict[str, Any]:
        """Get cache statistics."""
        return DataCache.stats()
