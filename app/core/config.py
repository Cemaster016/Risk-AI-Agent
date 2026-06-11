"""Application configuration module.

Loads all settings from environment variables using Pydantic Settings.
All configuration is centralised here — no hardcoded values elsewhere.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All Azure service credentials, application parameters, and feature
    flags are defined here. Values are read from environment variables
    or a .env file in the project root.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Azure Identity
    azure_tenant_id: str = "your-tenant-id"
    azure_client_id: str = "your-client-id"
    azure_client_secret: str = "your-client-secret"

    # Azure OpenAI
    azure_openai_endpoint: str = "https://your-resource.openai.azure.com/"
    azure_openai_api_key: str = "your-api-key-here"
    azure_openai_deployment: str = "gpt-4o"
    openai_api_version: str = "2024-02-15-preview"

    # Azure AI Search
    azure_search_endpoint: str = "https://your-search-service.search.windows.net"
    azure_search_api_key: str = "your-search-api-key"
    azure_search_index_name: str = "risk-documents"

    # Azure CosmosDB
    cosmos_endpoint: str = "https://your-cosmos.documents.azure.com:443/"
    cosmos_key: str = "your-cosmos-key"
    cosmos_database: str = "RiskAIAgent"
    cosmos_container: str = "Conversations"

    # Azure Key Vault
    key_vault_url: str = "https://your-keyvault.vault.azure.net/"

    # Azure Blob Storage
    storage_connection_string: str = (
        "DefaultEndpointsProtocol=https;AccountName=youraccount;"
        "AccountKey=yourkey;EndpointSuffix=core.windows.net"
    )
    storage_container_name: str = "risk-documents"

    # Application
    environment: str = "development"
    log_level: str = "INFO"
    max_document_size_mb: int = 50
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k_results: int = 5


@lru_cache()
def get_settings() -> Settings:
    """Return cached application settings instance.

    Uses lru_cache to ensure settings are loaded once and reused
    across the application lifecycle.

    Returns:
        Settings: The application settings instance.
    """
    return Settings()
