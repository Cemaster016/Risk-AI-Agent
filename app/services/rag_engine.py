"""RAG (Retrieval-Augmented Generation) pipeline service.

Implements the complete RAG workflow: document search via Azure AI Search,
context construction, Azure OpenAI generation, and conversation persistence.
All searches are branch-scoped to enforce role-based access control.
"""

import logging
import time
from typing import Optional

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings
from app.core.cosmos_client import ConversationStore

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Risk AI Agent, an intelligent credit risk assistant
for Risk Management Officers and Credit Analysts in a commercial bank.

RULES:
- Only answer based on the provided document context below.
- If the context does not contain enough information, say so clearly.
- When relevant financial data is present, calculate DTI, DSCR, and LTV ratios.
- Always show the formula used for any calculation.
- Flag incomplete or missing documents explicitly.
- Never fabricate financial figures or data not present in the context.
- Always cite the source document for each piece of information.
- Format answers professionally for Risk Officers.
- Use structured format for financial summaries.
- End CAM-related answers with a risk recommendation.

CONTEXT FROM DOCUMENTS:
{context}
"""


class RAGEngine:
    """Retrieval-Augmented Generation engine for document Q&A.

    Combines Azure AI Search for retrieval with Azure OpenAI for
    generation, maintaining conversation history in CosmosDB.
    All searches are scoped to the user's branch for RBAC.
    """

    def __init__(
        self,
        auth_helper: Optional[AzureAuthHelper] = None,
        conversation_store: Optional[ConversationStore] = None,
    ) -> None:
        """Initialise the RAG engine.

        Args:
            auth_helper: Optional AzureAuthHelper instance.
            conversation_store: Optional ConversationStore instance.
        """
        self._settings = get_settings()
        self._auth = auth_helper or AzureAuthHelper()
        self._conversation_store = conversation_store or ConversationStore(
            self._auth
        )

    def search_documents(
        self,
        query: str,
        branch_code: str,
        customer_id: Optional[str] = None,
        document_type: Optional[str] = None,
        top_k: Optional[int] = None,
    ) -> list[dict]:
        """Search Azure AI Search with branch-scoped filtering.

        Args:
            query: Natural language search query.
            branch_code: Mandatory branch code filter for RBAC enforcement.
            customer_id: Optional customer ID to narrow results.
            document_type: Optional document type filter.
            top_k: Number of top results to return. Defaults to config value.

        Returns:
            list[dict]: Ranked list of document chunks with scores, each
            containing 'chunk_id', 'text', 'score', 'document_id',
            'customer_id', 'document_type', and 'source_file'.
        """
        top_k = top_k or self._settings.top_k_results
        search_client = self._auth.get_search_client()

        # Build OData filter — branch_code is always mandatory
        filters = [f"branch_code eq '{branch_code}'"]
        if customer_id:
            filters.append(f"customer_id eq '{customer_id}'")
        if document_type:
            filters.append(f"document_type eq '{document_type}'")
        filter_expression = " and ".join(filters)

        try:
            results = search_client.search(
                search_text=query,
                filter=filter_expression,
                top=top_k,
                query_type="semantic",
                semantic_configuration_name="risk-semantic-config",
            )

            search_results = []
            for result in results:
                search_results.append({
                    "chunk_id": result.get("chunk_id", ""),
                    "text": result.get("text", ""),
                    "score": result.get("@search.score", 0.0),
                    "document_id": result.get("document_id", ""),
                    "customer_id": result.get("customer_id", ""),
                    "document_type": result.get("document_type", ""),
                    "source_file": result.get("source_file", ""),
                })

            logger.info(
                "Search returned %d results for query in branch %s",
                len(search_results),
                branch_code,
            )
            return search_results

        except Exception as e:
            logger.error("Search failed: %s", str(e))
            return []

    def build_context(self, search_results: list[dict]) -> str:
        """Build context string from search results with source attribution.

        Concatenates top document chunks into a single context string,
        adding source document references for each chunk. Truncates
        to fit within the model's context window safely.

        Args:
            search_results: List of search result dictionaries from
                search_documents().

        Returns:
            str: Formatted context string with source citations.
        """
        max_context_chars = 12000  # Safe limit for context window
        context_parts = []
        total_chars = 0

        for i, result in enumerate(search_results, 1):
            source_ref = (
                f"[Source {i}: {result.get('source_file', 'Unknown')} | "
                f"Type: {result.get('document_type', 'Unknown')}]"
            )
            chunk_text = f"{source_ref}\n{result['text']}\n"

            if total_chars + len(chunk_text) > max_context_chars:
                break

            context_parts.append(chunk_text)
            total_chars += len(chunk_text)

        context = "\n---\n".join(context_parts)
        logger.info(
            "Built context from %d chunks (%d chars)",
            len(context_parts),
            total_chars,
        )
        return context

    def answer_question(
        self,
        question: str,
        branch_code: str,
        user_email: str,
        session_id: str,
        customer_id: Optional[str] = None,
        document_type: Optional[str] = None,
    ) -> dict:
        """Execute the full RAG pipeline to answer a question.

        Pipeline steps:
        1. Load conversation history from CosmosDB
        2. Search relevant document chunks (branch-scoped)
        3. Build context from top results
        4. Call Azure OpenAI with system prompt + context + history
        5. Store Q&A turn in CosmosDB
        6. Return answer with sources and metadata

        Args:
            question: User's natural language question.
            branch_code: Branch code for RBAC-scoped search.
            user_email: Email of the requesting user.
            session_id: Conversation session identifier.
            customer_id: Optional customer ID to scope search.
            document_type: Optional document type filter.

        Returns:
            dict: Response containing:
                - answer: The generated answer text
                - sources: List of source documents referenced
                - session_id: The conversation session ID
                - tokens_used: Total tokens consumed
        """
        start_time = time.time()

        # Step 1: Load conversation history
        history = self._conversation_store.get_history(session_id)

        # Step 2: Search relevant documents
        search_results = self.search_documents(
            query=question,
            branch_code=branch_code,
            customer_id=customer_id,
            document_type=document_type,
        )

        # Step 3: Build context
        context = self.build_context(search_results)

        # Step 4: Call Azure OpenAI
        messages = self._build_messages(context, history, question)
        openai_client = self._auth.get_openai_client()

        try:
            response = openai_client.chat.completions.create(
                model=self._settings.azure_openai_deployment,
                messages=messages,
                temperature=0.1,
                max_tokens=2000,
            )
            answer = response.choices[0].message.content
            tokens_used = response.usage.total_tokens if response.usage else 0
        except Exception as e:
            logger.error("OpenAI call failed: %s", str(e))
            answer = (
                "I was unable to generate a response. Please try again "
                "or contact support if the issue persists."
            )
            tokens_used = 0

        # Step 5: Store conversation turns
        self._conversation_store.store_message(
            session_id=session_id,
            role="user",
            content=question,
            user_email=user_email,
            branch_code=branch_code,
        )
        self._conversation_store.store_message(
            session_id=session_id,
            role="assistant",
            content=answer,
            user_email=user_email,
            branch_code=branch_code,
        )

        # Step 6: Build response
        sources = [
            {
                "document_id": r.get("document_id", ""),
                "document_type": r.get("document_type", ""),
                "source_file": r.get("source_file", ""),
                "relevance_score": r.get("score", 0.0),
            }
            for r in search_results
        ]

        processing_time_ms = int((time.time() - start_time) * 1000)
        logger.info(
            "RAG pipeline completed in %dms, tokens=%d",
            processing_time_ms,
            tokens_used,
        )

        return {
            "answer": answer,
            "sources": sources,
            "session_id": session_id,
            "tokens_used": tokens_used,
            "processing_time_ms": processing_time_ms,
        }

    def _build_messages(
        self, context: str, history: list[dict], question: str
    ) -> list[dict]:
        """Build the messages array for the OpenAI API call.

        Args:
            context: Document context string.
            history: Previous conversation turns.
            question: Current user question.

        Returns:
            list[dict]: Messages formatted for the OpenAI chat API.
        """
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(context=context)}
        ]

        # Add conversation history
        for turn in history:
            messages.append({
                "role": turn["role"],
                "content": turn["content"],
            })

        # Add current question
        messages.append({"role": "user", "content": question})

        return messages
