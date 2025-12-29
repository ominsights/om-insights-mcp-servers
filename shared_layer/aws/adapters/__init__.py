"""
AWS Adapters
============

Adapters for AWS services.
"""

from shared_layer.aws.adapters.ssm_adapter import SSMAdapter
from shared_layer.aws.adapters.sqs_adapter import SQSAdapter

# Optional imports (may have additional dependencies)
try:
    from shared_layer.aws.adapters.dynamodb_adapter import DynamoDBAdapter
except ImportError:
    DynamoDBAdapter = None

try:
    from shared_layer.aws.adapters.s3_adapter import S3Adapter
except ImportError:
    S3Adapter = None

__all__ = [
    "SSMAdapter",
    "SQSAdapter",
    "DynamoDBAdapter",
    "S3Adapter",
]
