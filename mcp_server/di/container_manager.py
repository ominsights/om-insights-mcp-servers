# mcp_server/di/container_manager.py
"""
Container Lifecycle Manager
===========================

Singleton management for the DI container.
Following Context Engine's ContainerManager pattern.

Usage:
    # At application startup
    container = ContainerManager.initialize(db, config)
    
    # Get executor anywhere
    container = ContainerManager.get_container()
    executor = container.template_executor()
"""

from typing import Optional, Dict, Any

from dependency_injector import providers
from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.di.executor_container import ExecutorContainer, load_config
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.container")


class ContainerManager:
	"""
	Manages the lifecycle of the DI container as a singleton.
	
	Ensures container is initialized once at startup and reused.
	"""
	
	_instance: Optional[ExecutorContainer]=None
	_initialized: bool=False
	
	@classmethod
	def initialize(cls, db: AsyncIOMotorDatabase, config: Optional[Dict[str, Any]] = None) -> ExecutorContainer:
		"""
		Initialize the DI container.
		
		Args:
			db: MongoDB database connection
			config: Optional configuration override
		
		Returns:
			Initialized ExecutorContainer
		"""
		if cls._instance is None:
			cls._instance=ExecutorContainer()
			
			# Load default config from YAML, merge with any overrides
			default_config = load_config()
			merged_config={**default_config, **(config or {})}
			cls._instance.config.from_dict(merged_config)
			
			# Inject database
			cls._instance.db.override(providers.Object(db))
			
			cls._initialized=True
			logger.info("Container initialized", config_keys=list(merged_config.keys()))
		
		return cls._instance
	
	@classmethod
	def get_container(cls) -> ExecutorContainer:
		"""
		Get the singleton container instance.
		
		Raises:
			RuntimeError: If container not initialized
		"""
		if cls._instance is None:
			raise RuntimeError("Container not initialized. "
							   "Call ContainerManager.initialize(db) at startup.")
		return cls._instance
	
	@classmethod
	def is_initialized(cls) -> bool:
		"""Check if container is initialized."""
		return cls._initialized
	
	@classmethod
	def reset(cls) -> None:
		"""
		Reset container (for testing only).
		
		Do not use in production.
		"""
		cls._instance=None
		cls._initialized=False
		logger.warning("Container reset - testing only")