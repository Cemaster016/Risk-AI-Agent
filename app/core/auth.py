"""Azure authentication and client helper module.

Provides centralised credential management and Azure service client
creation. All clients are cached after first creation to avoid
repeated authentication overhead.
"""

import logging
from typing import Optional

from azure.cosmos import CosmosClient
from azure.identity import ClientSecretCredential, DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from openai import AzureOpenAI

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AzureAuthHelper:
    """Manages Azure service authentication and client creation.

    Uses DefaultAzureCredential for production environments and
    ClientSecretCredential for local development. All clients are
    cached after first instantiation.
    """

    def __init__(self) -> None:
        """Initialise the auth helper with empty client caches."""
        self._credential = None
        self._openai_client: Optional[AzureOpenAI] = None
        self._search_clients: dict[str, SearchClient] = {}
        self._blob_client: Optional[BlobServiceClient] = None
        self._cosmos_client: Optional[CosmosClient] = None
        self._keyvault_client: Optional[SecretClient] = None
        self._settings = get_settings()

    def get_credential(self):
        """Get Azure credential based on environment.

        Uses ClientSecretCredential in development (when all three
        identity env vars are set) and DefaultAzureCredential in
        production for managed identity support.

        Returns:
            Azure credential object suitable for authenticating
            against Azure services.
        """
        if self._credential is None:
            if self._settings.environment == "development":
                self._credential = ClientSecretCredential(
                    tenant_id=self._settings.azure_tenant_id,
                    client_id=self._settings.azure_client_id,
                    client_secret=self._settings.azure_client_secret,
                )
                logger.info("Using ClientSecretCredential (development)")
            else:
                self._credential = DefaultAzureCredential()
                logger.info("Using DefaultAzureCredential (production)")
        return self._credential

    def get_openai_client(self) -> AzureOpenAI:
        """Get configured Azure OpenAI client.

        Returns:
            AzureOpenAI: Client configured with endpoint, API key,
            and API version from settings.
        """
        if self._openai_client is None:
            self._openai_client = AzureOpenAI(
                azure_endpoint=self._settings.azure_openai_endpoint,
                api_key=self._settings.azure_openai_api_key,
                api_version=self._settings.openai_api_version,
            )
            logger.info("Azure OpenAI client initialised")
        return self._openai_client

    def get_search_client(self, index_name: Optional[str] = None) -> SearchClient:
        """Get Azure AI Search client for specified index.

        Args:
            index_name: Name of the search index. Defaults to the
                configured index name from settings.

        Returns:
            SearchClient: Client configured for the specified index.
        """
        index = index_name or self._settings.azure_search_index_name
        if index not in self._search_clients:
            from azure.core.credentials import AzureKeyCredential

            self._search_clients[index] = SearchClient(
                endpoint=self._settings.azure_search_endpoint,
                index_name=index,
                credential=AzureKeyCredential(self._settings.azure_search_api_key),
            )
            logger.info("Azure AI Search client initialised for index: %s", index)
        return self._search_clients[index]

    def get_blob_client(self) -> BlobServiceClient:
        """Get Azure Blob Storage service client.

        Returns:
            BlobServiceClient: Client configured with the storage
            connection string from settings.
        """
        if self._blob_client is None:
            self._blob_client = BlobServiceClient.from_connection_string(
                self._settings.storage_connection_string
            )
            logger.info("Azure Blob Storage client initialised")
        return self._blob_client

    def get_cosmos_client(self) -> CosmosClient:
        """Get Azure CosmosDB client.

        Returns:
            CosmosClient: Client configured with endpoint and key
            from settings.
        """
        if self._cosmos_client is None:
            self._cosmos_client = CosmosClient(
                url=self._settings.cosmos_endpoint,
                credential=self._settings.cosmos_key,
            )
            logger.info("Azure CosmosDB client initialised")
        return self._cosmos_client

    def get_secret(self, secret_name: str) -> str:
        """Fetch a secret from Azure Key Vault.

        Args:
            secret_name: Name of the secret to retrieve.

        Returns:
            str: The secret value.

        Raises:
            Exception: If the secret cannot be retrieved.
        """
        if self._keyvault_client is None:
            self._keyvault_client = SecretClient(
                vault_url=self._settings.key_vault_url,
                credential=self.get_credential(),
            )
            logger.info("Azure Key Vault client initialised")
        secret = self._keyvault_client.get_secret(secret_name)
        return secret.value
