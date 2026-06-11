"""Azure AI Search document indexer module.

Manages the Azure AI Search index lifecycle: creation, document upload
with embeddings, deletion, and statistics. Uses vector search with HNSW
algorithm and semantic search configuration.
"""

import logging
from typing import Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    HnswParameters,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class DocumentIndexer:
    """Manages Azure AI Search index operations.

    Handles index creation with vector and semantic search configuration,
    document batch upload with embedding generation, document deletion,
    and index statistics retrieval.
    """

    def __init__(self, auth_helper: Optional[AzureAuthHelper] = None) -> None:
        """Initialise the document indexer.

        Args:
            auth_helper: Optional AzureAuthHelper instance.
        """
        self._settings = get_settings()
        self._auth = auth_helper or AzureAuthHelper()
        self._index_client: Optional[SearchIndexClient] = None
        self._search_client: Optional[SearchClient] = None

    def _get_index_client(self) -> SearchIndexClient:
        """Get or create the Azure AI Search index management client.

        Returns:
            SearchIndexClient for managing index definitions.
        """
        if self._index_client is None:
            self._index_client = SearchIndexClient(
                endpoint=self._settings.azure_search_endpoint,
                credential=AzureKeyCredential(self._settings.azure_search_api_key),
            )
        return self._index_client

    def _get_search_client(self) -> SearchClient:
        """Get or create the Azure AI Search document client.

        Returns:
            SearchClient for document operations on the configured index.
        """
        if self._search_client is None:
            self._search_client = self._auth.get_search_client()
        return self._search_client

    def create_index(self) -> None:
        """Create the Azure AI Search index if it does not exist.

        Defines the index schema with fields for document chunks including:
        - chunk_id (key)
        - document_id, customer_id, branch_code (filterable)
        - document_type (filterable, facetable)
        - text (searchable with semantic configuration)
        - embedding (vector field, 1536 dimensions)
        - char_start, char_end (metadata)
        - source_file, uploaded_at, uploaded_by

        Configures:
        - Vector search with HNSW algorithm
        - Semantic search configuration
        """
        index_client = self._get_index_client()
        index_name = self._settings.azure_search_index_name

        fields = [
            SimpleField(
                name="chunk_id",
                type=SearchFieldDataType.String,
                key=True,
                filterable=True,
            ),
            SimpleField(
                name="document_id",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="customer_id",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="branch_code",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="document_type",
                type=SearchFieldDataType.String,
                filterable=True,
                facetable=True,
            ),
            SearchableField(
                name="text",
                type=SearchFieldDataType.String,
                analyzer_name="en.microsoft",
            ),
            SearchField(
                name="embedding",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,
                vector_search_profile_name="risk-vector-profile",
            ),
            SimpleField(
                name="char_start",
                type=SearchFieldDataType.Int32,
            ),
            SimpleField(
                name="char_end",
                type=SearchFieldDataType.Int32,
            ),
            SimpleField(
                name="source_file",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="uploaded_at",
                type=SearchFieldDataType.String,
                filterable=True,
                sortable=True,
            ),
            SimpleField(
                name="uploaded_by",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
        ]

        # Vector search configuration
        vector_search = VectorSearch(
            algorithms=[
                HnswAlgorithmConfiguration(
                    name="risk-hnsw-config",
                    parameters=HnswParameters(
                        m=4,
                        ef_construction=400,
                        ef_search=500,
                        metric="cosine",
                    ),
                )
            ],
            profiles=[
                VectorSearchProfile(
                    name="risk-vector-profile",
                    algorithm_configuration_name="risk-hnsw-config",
                )
            ],
        )

        # Semantic search configuration
        semantic_config = SemanticConfiguration(
            name="risk-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                content_fields=[SemanticField(field_name="text")],
            ),
        )
        semantic_search = SemanticSearch(configurations=[semantic_config])

        # Create the index
        index = SearchIndex(
            name=index_name,
            fields=fields,
            vector_search=vector_search,
            semantic_search=semantic_search,
        )

        try:
            index_client.create_or_update_index(index)
            logger.info("Index '%s' created/updated successfully", index_name)
        except Exception as e:
            logger.error("Failed to create index: %s", str(e))
            raise

    def index_documents(self, chunks: list[dict]) -> dict:
        """Batch upload document chunks to Azure AI Search.

        Generates embeddings for each chunk using Azure OpenAI
        text-embedding-ada-002 before uploading to the index.

        Args:
            chunks: List of chunk dictionaries with text and metadata.
                Each chunk must contain at minimum: chunk_id, text,
                document_id, customer_id, branch_code, document_type.

        Returns:
            dict: Results containing:
                - indexed: Number of successfully indexed chunks
                - failed: Number of failed chunks
                - errors: List of error messages for failures
        """
        search_client = self._get_search_client()
        openai_client = self._auth.get_openai_client()

        indexed = 0
        failed = 0
        errors = []

        # Process in batches of 100
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]

            # Generate embeddings for the batch
            documents = []
            for chunk in batch:
                try:
                    embedding_response = openai_client.embeddings.create(
                        model="text-embedding-ada-002",
                        input=chunk["text"][:8000],  # Token limit safety
                    )
                    embedding = embedding_response.data[0].embedding

                    document = {
                        "chunk_id": chunk["chunk_id"],
                        "document_id": chunk.get("document_id", ""),
                        "customer_id": chunk.get("customer_id", ""),
                        "branch_code": chunk.get("branch_code", ""),
                        "document_type": chunk.get("document_type", ""),
                        "text": chunk["text"],
                        "embedding": embedding,
                        "char_start": chunk.get("char_start", 0),
                        "char_end": chunk.get("char_end", 0),
                        "source_file": chunk.get("source_file", ""),
                        "uploaded_at": chunk.get("uploaded_at", ""),
                        "uploaded_by": chunk.get("uploaded_by", ""),
                    }
                    documents.append(document)
                except Exception as e:
                    failed += 1
                    errors.append(
                        f"Embedding failed for chunk {chunk.get('chunk_id', '?')}: {str(e)}"
                    )

            # Upload batch to index
            if documents:
                try:
                    result = search_client.upload_documents(documents=documents)
                    for r in result:
                        if r.succeeded:
                            indexed += 1
                        else:
                            failed += 1
                            errors.append(
                                f"Index upload failed for {r.key}: {r.error_message}"
                            )
                except Exception as e:
                    failed += len(documents)
                    errors.append(f"Batch upload failed: {str(e)}")

        logger.info(
            "Indexing complete: %d indexed, %d failed", indexed, failed
        )
        return {"indexed": indexed, "failed": failed, "errors": errors}

    def delete_documents(self, document_id: str) -> dict:
        """Remove all chunks for a document from the index.

        Args:
            document_id: The document identifier whose chunks
                should be deleted.

        Returns:
            dict: Result with number of deleted chunks.
        """
        search_client = self._get_search_client()
        deleted = 0

        try:
            # Search for all chunks with this document_id
            results = search_client.search(
                search_text="*",
                filter=f"document_id eq '{document_id}'",
                select=["chunk_id"],
                top=1000,
            )

            chunk_ids = [{"chunk_id": r["chunk_id"]} for r in results]

            if chunk_ids:
                delete_result = search_client.delete_documents(
                    documents=chunk_ids
                )
                for r in delete_result:
                    if r.succeeded:
                        deleted += 1

            logger.info(
                "Deleted %d chunks for document %s", deleted, document_id
            )
        except Exception as e:
            logger.error("Delete failed for document %s: %s", document_id, str(e))

        return {"deleted": deleted}

    def get_index_stats(self) -> dict:
        """Retrieve index statistics.

        Returns:
            dict: Index statistics including:
                - index_name: Name of the index
                - document_count: Number of documents in the index
                - storage_size_bytes: Storage size in bytes
        """
        index_client = self._get_index_client()
        index_name = self._settings.azure_search_index_name

        try:
            stats = index_client.get_index_statistics(index_name)
            return {
                "index_name": index_name,
                "document_count": stats.document_count,
                "storage_size_bytes": stats.storage_size,
            }
        except Exception as e:
            logger.error("Failed to get index stats: %s", str(e))
            return {
                "index_name": index_name,
                "document_count": -1,
                "storage_size_bytes": -1,
            }
