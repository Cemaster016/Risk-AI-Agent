"""CosmosDB conversation store module.

Manages chat session persistence in Azure CosmosDB. Each message is stored
with metadata including branch_code as the partition key for data governance.
Sessions expire after 24 hours via CosmosDB TTL.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from azure.cosmos import ContainerProxy, PartitionKey
from azure.cosmos.exceptions import CosmosHttpResponseError

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 86400  # 24 hours


class ConversationStore:
    """Manages conversation history storage in Azure CosmosDB.

    Messages are partitioned by branch_code to enforce data governance.
    Each session has a 24-hour TTL after which messages are automatically
    purged by CosmosDB.
    """

    def __init__(self, auth_helper: Optional[AzureAuthHelper] = None) -> None:
        """Initialise the conversation store.

        Args:
            auth_helper: Optional AzureAuthHelper instance. Creates a
                new one if not provided.
        """
        self._settings = get_settings()
        self._auth = auth_helper or AzureAuthHelper()
        self._container: Optional[ContainerProxy] = None

    def _get_container(self) -> ContainerProxy:
        """Get or create the CosmosDB container reference.

        Returns:
            ContainerProxy: The Conversations container proxy.
        """
        if self._container is None:
            client = self._auth.get_cosmos_client()
            database = client.get_database_client(self._settings.cosmos_database)
            self._container = database.get_container_client(
                self._settings.cosmos_container
            )
            logger.info("CosmosDB container reference acquired")
        return self._container

    def store_message(
        self,
        session_id: str,
        role: str,
        content: str,
        user_email: str,
        branch_code: str,
    ) -> dict:
        """Store a conversation message in CosmosDB.

        Args:
            session_id: Unique identifier for the conversation session.
            role: Message role — 'user' or 'assistant'.
            content: The message content text.
            user_email: Email of the user who owns this session.
            branch_code: Branch code used as partition key for data governance.

        Returns:
            dict: The stored message document including generated ID and timestamp.

        Raises:
            CosmosHttpResponseError: If the write operation fails.
        """
        container = self._get_container()
        message = {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": role,
            "content": content,
            "user_email": user_email,
            "branch_code": branch_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "ttl": TTL_SECONDS,
        }
        try:
            result = container.create_item(item=message)
            logger.info(
                "Stored message for session %s, role=%s", session_id, role
            )
            return result
        except CosmosHttpResponseError as e:
            logger.error("Failed to store message: %s", e.message)
            raise

    def get_history(self, session_id: str, max_turns: int = 10) -> list[dict]:
        """Retrieve conversation history for a session.

        Args:
            session_id: The session identifier to retrieve history for.
            max_turns: Maximum number of messages to return (most recent).
                Defaults to 10.

        Returns:
            list[dict]: List of message dicts ordered by timestamp ascending,
            each containing 'role', 'content', and 'timestamp'.
        """
        container = self._get_container()
        query = (
            "SELECT c.role, c.content, c.timestamp "
            "FROM c WHERE c.session_id = @session_id "
            "ORDER BY c.timestamp DESC OFFSET 0 LIMIT @max_turns"
        )
        parameters = [
            {"name": "@session_id", "value": session_id},
            {"name": "@max_turns", "value": max_turns},
        ]
        try:
            items = list(
                container.query_items(
                    query=query,
                    parameters=parameters,
                    enable_cross_partition_query=True,
                )
            )
            # Return in chronological order
            items.reverse()
            logger.info(
                "Retrieved %d messages for session %s", len(items), session_id
            )
            return items
        except CosmosHttpResponseError as e:
            logger.error("Failed to retrieve history: %s", e.message)
            return []

    def clear_session(self, session_id: str) -> int:
        """Delete all messages for a given session.

        Args:
            session_id: The session identifier to clear.

        Returns:
            int: Number of messages deleted.
        """
        container = self._get_container()
        query = (
            "SELECT c.id, c.branch_code FROM c "
            "WHERE c.session_id = @session_id"
        )
        parameters = [{"name": "@session_id", "value": session_id}]
        deleted = 0
        try:
            items = list(
                container.query_items(
                    query=query,
                    parameters=parameters,
                    enable_cross_partition_query=True,
                )
            )
            for item in items:
                container.delete_item(
                    item=item["id"],
                    partition_key=item["branch_code"],
                )
                deleted += 1
            logger.info(
                "Cleared %d messages for session %s", deleted, session_id
            )
        except CosmosHttpResponseError as e:
            logger.error("Failed to clear session: %s", e.message)
        return deleted
