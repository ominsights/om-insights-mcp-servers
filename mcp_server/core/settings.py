from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # v2 style config:
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",          # ignore unknown env vars instead of erroring
        case_sensitive=False,
    )

    # AWS / Bedrock
    aws_profile: str = "Haswanth"
    aws_region: str = "us-east-1"
    bedrock_model_id: str = "amazon.titan-embed-text-v2:0"

    # AOSS
    aoss_endpoint: str = "https://search-ominsightstest-4uga2ounjobiu5ycfm754l4zca.us-east-1.es.amazonaws.com"
    aoss_index_name: str = "sales_template_v1"

settings = Settings()
