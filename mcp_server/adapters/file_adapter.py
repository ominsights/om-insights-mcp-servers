"""
File Upload Adapter
===================

Adapter for fetching data from file-based sources.
Supports files stored in S3, local filesystem, or GCS.

Supported Formats:
- JSON
- CSV
- Excel (xlsx)
"""

from typing import Dict, List, Any, Optional
import json

from mcp_server.adapters.base import BaseDataSourceAdapter, AdapterConfig


class FileUploadAdapter(BaseDataSourceAdapter):
    """
    Adapter for file-based data sources.
    
    Configuration Options:
    - storage_type: Where files are stored (s3, local, gcs)
    - bucket: S3/GCS bucket name (for cloud storage)
    - file_path: Path to the file
    - file_format: Format of the file (json, csv, excel)
    - refresh_interval: How often to re-read the file (seconds)
    """
    
    async def fetch_data(
        self,
        config: AdapterConfig,
        business_config: Any
    ) -> List[Dict[str, Any]]:
        """Fetch data from file storage."""
        source_config = config.source_config
        storage_type = source_config.get("storage_type", "s3")
        file_format = source_config.get("file_format", "json")
        
        # Read file content based on storage type
        content = await self._read_file(source_config, storage_type)
        
        # Parse based on format
        data = self._parse_content(content, file_format)
        
        return data if isinstance(data, list) else [data]
    
    async def fetch_single(
        self,
        config: AdapterConfig,
        business_config: Any,
        item_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single item from file (searches through all data)."""
        all_data = await self.fetch_data(config, business_config)
        
        for item in all_data:
            if item.get("_id") == item_id or item.get("id") == item_id:
                return item
        
        return None
    
    async def _read_file(self, source_config: Dict, storage_type: str) -> str:
        """Read file content based on storage type."""
        if storage_type == "s3":
            return await self._read_from_s3(source_config)
        elif storage_type == "local":
            return await self._read_from_local(source_config)
        elif storage_type == "gcs":
            return await self._read_from_gcs(source_config)
        else:
            raise ValueError(f"Unsupported storage type: {storage_type}")
    
    async def _read_from_s3(self, source_config: Dict) -> str:
        """Read file from AWS S3."""
        import boto3
        
        bucket = source_config.get("bucket", "")
        file_path = source_config.get("file_path", "")
        
        s3 = boto3.client("s3")
        response = s3.get_object(Bucket=bucket, Key=file_path)
        return response["Body"].read().decode("utf-8")
    
    async def _read_from_local(self, source_config: Dict) -> str:
        """Read file from local filesystem."""
        file_path = source_config.get("file_path", "")
        
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    
    async def _read_from_gcs(self, source_config: Dict) -> str:
        """Read file from Google Cloud Storage."""
        from google.cloud import storage
        
        bucket_name = source_config.get("bucket", "")
        file_path = source_config.get("file_path", "")
        
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(file_path)
        return blob.download_as_text()
    
    def _parse_content(self, content: str, file_format: str) -> List[Dict]:
        """Parse file content based on format."""
        if file_format == "json":
            return self._parse_json(content)
        elif file_format == "csv":
            return self._parse_csv(content)
        elif file_format == "excel":
            raise ValueError("Excel parsing requires binary content - use different method")
        else:
            raise ValueError(f"Unsupported file format: {file_format}")
    
    def _parse_json(self, content: str) -> List[Dict]:
        """Parse JSON content."""
        data = json.loads(content)
        
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            # Try common patterns
            for key in ["data", "items", "records"]:
                if key in data and isinstance(data[key], list):
                    return data[key]
            return [data]
        
        return []
    
    def _parse_csv(self, content: str) -> List[Dict]:
        """Parse CSV content to list of dicts."""
        import csv
        from io import StringIO
        
        reader = csv.DictReader(StringIO(content))
        return list(reader)
    
    def validate_config(self, source_config: Dict[str, Any]) -> bool:
        """Validate file source configuration."""
        if "file_path" not in source_config:
            raise ValueError("File adapter requires 'file_path' in config")
        if "storage_type" not in source_config:
            raise ValueError("File adapter requires 'storage_type' in config")
        return True
    
    async def health_check(self, source_config: Dict[str, Any]) -> bool:
        """Check if the file is accessible."""
        try:
            storage_type = source_config.get("storage_type", "local")
            await self._read_file(source_config, storage_type)
            return True
        except Exception:
            return False
