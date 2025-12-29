"""
Business Registry
Manages business configurations, data source connections, and tool availability.
Each business is registered here with its domain, data sources, and custom configurations.

Design Principles:
- Multi-Tenant: Single codebase serves all businesses
- Flexible Data Sources: Support various data storage options
- Configuration-Driven: Business differences handled via config
- Zero-Code Onboarding: New businesses = new config entry, no code changes
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

from mcp_server.registry.domain_registry import (
    DataSourceType,
    get_domain,
    get_domain_config_defaults,
    DOMAIN_REGISTRY
)
from mcp_server.infrastructure.database import get_db


# =============================================================================
# DATA SOURCE CONFIGURATIONS
# =============================================================================

@dataclass
class MongoDBSource:
    """Configuration for MongoDB data source"""
    source_type: str = DataSourceType.MONGODB
    collection: str = ""  # Collection name in our MongoDB
    id_field: str = "_id"  # Field used as document ID
    
    def to_dict(self) -> Dict:
        return {
            "source_type": self.source_type,
            "collection": self.collection,
            "id_field": self.id_field
        }


@dataclass
class ExternalAPISource:
    """Configuration for external API data source"""
    source_type: str = DataSourceType.EXTERNAL_API
    base_url: str = ""
    auth_type: str = "none"  # none, api_key, oauth, basic
    auth_config: Dict = field(default_factory=dict)  # API key, credentials, etc.
    endpoints: Dict[str, str] = field(default_factory=dict)  # {data_type: endpoint}
    headers: Dict[str, str] = field(default_factory=dict)
    rate_limit: int = 100  # requests per minute
    
    def to_dict(self) -> Dict:
        return {
            "source_type": self.source_type,
            "base_url": self.base_url,
            "auth_type": self.auth_type,
            "auth_config": self.auth_config,
            "endpoints": self.endpoints,
            "headers": self.headers,
            "rate_limit": self.rate_limit
        }


@dataclass
class FileUploadSource:
    """Configuration for file-based data source (S3, local storage)"""
    source_type: str = DataSourceType.FILE_UPLOAD
    storage_type: str = "s3"  # s3, local, gcs
    bucket: str = ""
    file_path: str = ""
    file_format: str = "json"  # json, csv, excel
    refresh_interval: int = 3600  # seconds between re-reads
    last_synced: Optional[datetime] = None
    
    def to_dict(self) -> Dict:
        return {
            "source_type": self.source_type,
            "storage_type": self.storage_type,
            "bucket": self.bucket,
            "file_path": self.file_path,
            "file_format": self.file_format,
            "refresh_interval": self.refresh_interval,
            "last_synced": self.last_synced.isoformat() if self.last_synced else None
        }


@dataclass
class ExternalDBSource:
    """Configuration for external database data source"""
    source_type: str = DataSourceType.EXTERNAL_DB
    db_type: str = "postgresql"  # postgresql, mysql, mongodb, sqlserver
    connection_string: str = ""  # Encrypted connection string
    query_templates: Dict[str, str] = field(default_factory=dict)  # {data_type: SQL/query}
    read_only: bool = True
    
    def to_dict(self) -> Dict:
        return {
            "source_type": self.source_type,
            "db_type": self.db_type,
            "connection_string": "***ENCRYPTED***",  # Never expose
            "query_templates": self.query_templates,
            "read_only": self.read_only
        }


@dataclass
class GoogleSheetsSource:
    """Configuration for Google Sheets data source"""
    source_type: str = DataSourceType.GOOGLE_SHEETS
    spreadsheet_id: str = ""
    sheet_mappings: Dict[str, str] = field(default_factory=dict)  # {data_type: sheet_name}
    credentials_secret: str = ""  # Reference to stored credentials
    refresh_interval: int = 300  # seconds
    
    def to_dict(self) -> Dict:
        return {
            "source_type": self.source_type,
            "spreadsheet_id": self.spreadsheet_id,
            "sheet_mappings": self.sheet_mappings,
            "refresh_interval": self.refresh_interval
        }


# =============================================================================
# BUSINESS CONFIGURATION
# =============================================================================

@dataclass
class BusinessConfig:
    """Complete configuration for a business"""
    business_id: str
    business_name: str
    domain: str
    subdomain: str
    
    # Data source configurations per data type
    data_sources: Dict[str, Dict] = field(default_factory=dict)
    
    # Tool enablement (NEW: layered approach)
    # enabled_tools is now COMPUTED from layers, not stored
    # These are business-specific OVERRIDES only:
    custom_tools: List[str] = field(default_factory=list)    # Business-specific additions
    disabled_tools: List[str] = field(default_factory=list)  # Business-specific exclusions
    
    # Legacy: kept for backward compatibility, but prefer custom_tools/disabled_tools
    enabled_tools: List[str] = field(default_factory=list)
    
    # Domain-specific configuration overrides
    config: Dict[str, Any] = field(default_factory=dict)
    
    # Data structure hints (how to parse the data)
    data_structures: Dict[str, str] = field(default_factory=dict)
    
    # Field mappings (map business fields to standard fields)
    field_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)
    
    # Business metadata
    location: Dict[str, Any] = field(default_factory=dict)
    contact: Dict[str, str] = field(default_factory=dict)
    timezone: str = "Asia/Kolkata"
    currency: str = "INR"
    
    # Status
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict:
        return {
            "_id": self.business_id,
            "business_name": self.business_name,
            "domain": self.domain,
            "subdomain": self.subdomain,
            "data_sources": self.data_sources,
            "custom_tools": self.custom_tools,
            "disabled_tools": self.disabled_tools,
            "enabled_tools": self.enabled_tools,  # Legacy
            "config": self.config,
            "data_structures": self.data_structures,
            "field_mappings": self.field_mappings,
            "location": self.location,
            "contact": self.contact,
            "timezone": self.timezone,
            "currency": self.currency,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> "BusinessConfig":
        return cls(
            business_id=data.get("_id", ""),
            business_name=data.get("business_name", ""),
            domain=data.get("domain", ""),
            subdomain=data.get("subdomain", ""),
            data_sources=data.get("data_sources", {}),
            custom_tools=data.get("custom_tools", []),
            disabled_tools=data.get("disabled_tools", []),
            enabled_tools=data.get("enabled_tools", []),  # Legacy
            config=data.get("config", {}),
            data_structures=data.get("data_structures", {}),
            field_mappings=data.get("field_mappings", {}),
            location=data.get("location", {}),
            contact=data.get("contact", {}),
            timezone=data.get("timezone", "Asia/Kolkata"),
            currency=data.get("currency", "INR"),
            is_active=data.get("is_active", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None
        )


# =============================================================================
# BUSINESS REGISTRY SERVICE
# =============================================================================

class BusinessRegistry:
    """
    Service for managing business registrations.
    Handles CRUD operations and business lookups.
    """
    
    COLLECTION = "business_registry"
    
    # In-memory cache for frequently accessed businesses
    _cache: Dict[str, BusinessConfig] = {}
    _cache_ttl: int = 300  # 5 minutes
    
    @classmethod
    def get_business(cls, business_id: str) -> Optional[BusinessConfig]:
        """Get business configuration by ID"""
        # Check cache first
        if business_id in cls._cache:
            return cls._cache[business_id]
        
        # Query database
        db = get_db()
        data = db[cls.COLLECTION].find_one({"_id": business_id})
        
        if not data:
            return None
        
        config = BusinessConfig.from_dict(data)
        
        # Cache it
        cls._cache[business_id] = config
        
        return config
    
    @classmethod
    def register_business(cls, config: BusinessConfig) -> str:
        """Register a new business"""
        db = get_db()
        
        # Set timestamps
        config.created_at = datetime.utcnow()
        config.updated_at = datetime.utcnow()
        
        # Validate domain
        if config.domain not in DOMAIN_REGISTRY:
            raise ValueError(f"Invalid domain: {config.domain}")
        
        # Set default tools if not specified
        if not config.enabled_tools:
            domain = get_domain(config.domain)
            config.enabled_tools = [t["name"] for t in domain.get("tools", [])]
        
        # Set default config if not specified
        if not config.config:
            config.config = get_domain_config_defaults(config.domain)
        
        # Insert into database
        db[cls.COLLECTION].insert_one(config.to_dict())
        
        # Clear cache
        cls._cache.pop(config.business_id, None)
        
        return config.business_id
    
    @classmethod
    def update_business(cls, business_id: str, updates: Dict[str, Any]) -> bool:
        """Update business configuration"""
        db = get_db()
        
        updates["updated_at"] = datetime.utcnow().isoformat()
        
        result = db[cls.COLLECTION].update_one(
            {"_id": business_id},
            {"$set": updates}
        )
        
        # Clear cache
        cls._cache.pop(business_id, None)
        
        return result.modified_count > 0
    
    @classmethod
    def delete_business(cls, business_id: str) -> bool:
        """Delete a business (soft delete - sets is_active=False)"""
        return cls.update_business(business_id, {"is_active": False})
    
    @classmethod
    def list_businesses(
        cls,
        domain: Optional[str] = None,
        subdomain: Optional[str] = None,
        is_active: bool = True
    ) -> List[BusinessConfig]:
        """List businesses with optional filters"""
        db = get_db()
        
        query = {"is_active": is_active}
        if domain:
            query["domain"] = domain
        if subdomain:
            query["subdomain"] = subdomain
        
        results = db[cls.COLLECTION].find(query)
        return [BusinessConfig.from_dict(doc) for doc in results]
    
    @classmethod
    def get_enabled_tools(cls, business_id: str) -> List[str]:
        """Get list of enabled tools for a business"""
        config = cls.get_business(business_id)
        if not config:
            return []
        return config.enabled_tools
    
    @classmethod
    def get_data_source(cls, business_id: str, data_type: str) -> Optional[Dict]:
        """Get data source configuration for a specific data type"""
        config = cls.get_business(business_id)
        if not config:
            return None
        return config.data_sources.get(data_type)
    
    @classmethod
    def is_tool_enabled(cls, business_id: str, tool_name: str) -> bool:
        """Check if a specific tool is enabled for a business"""
        config = cls.get_business(business_id)
        if not config:
            return False
        return tool_name in config.enabled_tools
    
    @classmethod
    def clear_cache(cls, business_id: Optional[str] = None):
        """Clear business cache"""
        if business_id:
            cls._cache.pop(business_id, None)
        else:
            cls._cache.clear()


# =============================================================================
# HELPER FUNCTIONS FOR ONBOARDING
# =============================================================================

def create_mongodb_business(
    business_id: str,
    business_name: str,
    domain: str,
    subdomain: str,
    location: Dict[str, Any],
    contact: Dict[str, str],
    data_structures: Optional[Dict[str, str]] = None,
    field_mappings: Optional[Dict[str, Dict[str, str]]] = None
) -> BusinessConfig:
    """
    Helper to create a business config for MongoDB-stored data.
    This is the simplest onboarding path - data stored in our MongoDB.
    """
    config = BusinessConfig(
        business_id=business_id,
        business_name=business_name,
        domain=domain,
        subdomain=subdomain,
        location=location,
        contact=contact,
        data_structures=data_structures or {},
        field_mappings=field_mappings or {},
        data_sources={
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
                "id_pattern": "{business_short_id}_faqs"
            },
            "policies": {
                "source_type": DataSourceType.MONGODB,
                "collection": "static_resources",
                "id_pattern": "{business_short_id}_policies"
            },
            "promotions": {
                "source_type": DataSourceType.MONGODB,
                "collection": "static_resources",
                "id_pattern": "{business_short_id}_promotions"
            }
        }
    )
    
    return config


def create_api_business(
    business_id: str,
    business_name: str,
    domain: str,
    subdomain: str,
    api_base_url: str,
    api_auth_type: str,
    api_auth_config: Dict,
    api_endpoints: Dict[str, str],
    location: Dict[str, Any],
    contact: Dict[str, str]
) -> BusinessConfig:
    """
    Helper to create a business config for external API data source.
    For businesses that have their own API.
    """
    config = BusinessConfig(
        business_id=business_id,
        business_name=business_name,
        domain=domain,
        subdomain=subdomain,
        location=location,
        contact=contact,
        data_sources={
            data_type: {
                "source_type": DataSourceType.EXTERNAL_API,
                "base_url": api_base_url,
                "auth_type": api_auth_type,
                "auth_config": api_auth_config,
                "endpoint": endpoint
            }
            for data_type, endpoint in api_endpoints.items()
        }
    )
    
    return config


def create_file_business(
    business_id: str,
    business_name: str,
    domain: str,
    subdomain: str,
    storage_type: str,
    bucket: str,
    file_mappings: Dict[str, str],  # {data_type: file_path}
    file_format: str,
    location: Dict[str, Any],
    contact: Dict[str, str]
) -> BusinessConfig:
    """
    Helper to create a business config for file-based data source.
    For businesses that upload CSV/JSON/Excel files.
    """
    config = BusinessConfig(
        business_id=business_id,
        business_name=business_name,
        domain=domain,
        subdomain=subdomain,
        location=location,
        contact=contact,
        data_sources={
            data_type: {
                "source_type": DataSourceType.FILE_UPLOAD,
                "storage_type": storage_type,
                "bucket": bucket,
                "file_path": file_path,
                "file_format": file_format
            }
            for data_type, file_path in file_mappings.items()
        }
    )
    
    return config
