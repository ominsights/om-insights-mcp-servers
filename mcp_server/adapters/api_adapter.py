"""
External API Adapter
====================

Adapter for fetching data from external REST APIs.
For businesses that have their own API endpoints.

Supported Authentication:
- None (public APIs)
- API Key (header-based)
- Bearer Token
- Basic Auth
"""

from typing import Dict, List, Any, Optional
import httpx

from mcp_server.adapters.base import BaseDataSourceAdapter, AdapterConfig


class ExternalAPIAdapter(BaseDataSourceAdapter):
    """
    Adapter for external REST API data sources.
    
    Configuration Options:
    - base_url: Base URL of the API
    - endpoint: Specific endpoint path
    - auth_type: Authentication type (none, api_key, bearer, basic)
    - auth_config: Authentication credentials
    - headers: Additional headers
    - timeout: Request timeout in seconds (default: 30)
    """
    
    DEFAULT_TIMEOUT = 30
    
    async def fetch_data(
        self,
        config: AdapterConfig,
        business_config: Any
    ) -> List[Dict[str, Any]]:
        """Fetch data from external API."""
        source_config = config.source_config
        
        # Build request
        url = self._build_url(source_config)
        headers = self._build_headers(source_config)
        timeout = source_config.get("timeout", self.DEFAULT_TIMEOUT)
        
        # Make request
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                url,
                headers=headers,
                params=config.filters
            )
            response.raise_for_status()
            
            return self._parse_response(response.json())
    
    async def fetch_single(
        self,
        config: AdapterConfig,
        business_config: Any,
        item_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single item from external API."""
        source_config = config.source_config
        
        # Build URL with item ID
        base_url = self._build_url(source_config)
        url = f"{base_url}/{item_id}"
        headers = self._build_headers(source_config)
        timeout = source_config.get("timeout", self.DEFAULT_TIMEOUT)
        
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, headers=headers)
            
            if response.status_code == 404:
                return None
            
            response.raise_for_status()
            return response.json()
    
    def _build_url(self, source_config: Dict) -> str:
        """Build the full URL from base_url and endpoint."""
        base_url = source_config.get("base_url", "").rstrip("/")
        endpoint = source_config.get("endpoint", "").lstrip("/")
        return f"{base_url}/{endpoint}" if endpoint else base_url
    
    def _build_headers(self, source_config: Dict) -> Dict[str, str]:
        """Build request headers including authentication."""
        headers = dict(source_config.get("headers", {}))
        
        auth_type = source_config.get("auth_type", "none")
        auth_config = source_config.get("auth_config", {})
        
        if auth_type == "api_key":
            header_name = auth_config.get("header_name", "X-API-Key")
            headers[header_name] = auth_config.get("api_key", "")
        
        elif auth_type == "bearer":
            headers["Authorization"] = f"Bearer {auth_config.get('token', '')}"
        
        elif auth_type == "basic":
            import base64
            credentials = f"{auth_config.get('username', '')}:{auth_config.get('password', '')}"
            encoded = base64.b64encode(credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        
        return headers
    
    def _parse_response(self, data: Any) -> List[Dict[str, Any]]:
        """
        Parse API response into list of items.
        Handles common response patterns.
        """
        if isinstance(data, list):
            return data
        
        if isinstance(data, dict):
            # Try common response patterns
            for key in ["data", "items", "results", "records", "content"]:
                if key in data and isinstance(data[key], list):
                    return data[key]
            # Single item response
            return [data]
        
        return []
    
    def validate_config(self, source_config: Dict[str, Any]) -> bool:
        """Validate API source configuration."""
        if "base_url" not in source_config:
            raise ValueError("API adapter requires 'base_url' in config")
        return True
    
    async def health_check(self, source_config: Dict[str, Any]) -> bool:
        """Check if the API is accessible."""
        try:
            url = self._build_url(source_config)
            headers = self._build_headers(source_config)
            
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.head(url, headers=headers)
                return response.status_code < 500
        except Exception:
            return False
