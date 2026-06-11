"""Tests for the RAGEngine service.

Covers search document filtering, context building, message construction,
and the answer_question pipeline with mocked Azure services.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.rag_engine import RAGEngine, SYSTEM_PROMPT


@pytest.fixture
def mock_auth():
    """Create a mocked AzureAuthHelper."""
    auth = MagicMock()
    return auth


@pytest.fixture
def mock_conversation_store():
    """Create a mocked ConversationStore."""
    store = MagicMock()
    store.get_history.return_value = []
    store.store_message.return_value = {"id": "msg-001"}
    return store


@pytest.fixture
def rag_engine(mock_auth, mock_conversation_store):
    """Create a RAGEngine with mocked dependencies."""
    engine = RAGEngine(
        auth_helper=mock_auth,
        conversation_store=mock_conversation_store,
    )
    return engine


class TestSearchDocuments:
    """Test cases for document search functionality."""

    def test_search_applies_branch_filter(self, rag_engine, mock_auth):
        """Search should always include branch_code filter."""
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([])
        mock_auth.get_search_client.return_value = mock_search_client

        rag_engine.search_documents(
            query="test query",
            branch_code="BR001",
        )

        call_kwargs = mock_search_client.search.call_args[1]
        assert "branch_code eq 'BR001'" in call_kwargs["filter"]

    def test_search_applies_customer_filter(self, rag_engine, mock_auth):
        """Search with customer_id should include it in filter."""
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([])
        mock_auth.get_search_client.return_value = mock_search_client

        rag_engine.search_documents(
            query="test query",
            branch_code="BR001",
            customer_id="CUST-001",
        )

        call_kwargs = mock_search_client.search.call_args[1]
        assert "customer_id eq 'CUST-001'" in call_kwargs["filter"]

    def test_search_applies_document_type_filter(self, rag_engine, mock_auth):
        """Search with document_type should include it in filter."""
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([])
        mock_auth.get_search_client.return_value = mock_search_client

        rag_engine.search_documents(
            query="test query",
            branch_code="BR001",
            document_type="bank_statement",
        )

        call_kwargs = mock_search_client.search.call_args[1]
        assert "document_type eq 'bank_statement'" in call_kwargs["filter"]

    def test_search_returns_structured_results(self, rag_engine, mock_auth):
        """Search results should be structured with expected fields."""
        mock_result = {
            "chunk_id": "chunk-001",
            "text": "Sample text content",
            "@search.score": 0.95,
            "document_id": "DOC-001",
            "customer_id": "CUST-001",
            "document_type": "bank_statement",
            "source_file": "statement.pdf",
        }
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([mock_result])
        mock_auth.get_search_client.return_value = mock_search_client

        results = rag_engine.search_documents(
            query="test", branch_code="BR001"
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "chunk-001"
        assert results[0]["score"] == 0.95
        assert results[0]["text"] == "Sample text content"


class TestBuildContext:
    """Test cases for context construction from search results."""

    def test_build_context_includes_source_attribution(self, rag_engine):
        """Context should include source references for each chunk."""
        search_results = [
            {
                "text": "Customer has salary income of N1,500,000 monthly.",
                "source_file": "bank_statement.pdf",
                "document_type": "bank_statement",
            }
        ]

        context = rag_engine.build_context(search_results)
        assert "bank_statement.pdf" in context
        assert "N1,500,000" in context

    def test_build_context_truncates_at_limit(self, rag_engine):
        """Context should not exceed maximum character limit."""
        # Create many large results
        search_results = [
            {
                "text": "A" * 5000,
                "source_file": f"doc_{i}.pdf",
                "document_type": "bank_statement",
            }
            for i in range(10)
        ]

        context = rag_engine.build_context(search_results)
        # Should be within reasonable bounds (12000 chars max + source refs)
        assert len(context) < 15000

    def test_build_context_empty_results(self, rag_engine):
        """Empty search results should return empty context."""
        context = rag_engine.build_context([])
        assert context == ""


class TestAnswerQuestion:
    """Test cases for the full RAG answer pipeline."""

    def test_answer_question_calls_pipeline(
        self, rag_engine, mock_auth, mock_conversation_store
    ):
        """answer_question should execute the full pipeline."""
        # Mock search client
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([
            {
                "chunk_id": "c1",
                "text": "Income is N500,000 per month",
                "@search.score": 0.9,
                "document_id": "D1",
                "customer_id": "CUST-001",
                "document_type": "bank_statement",
                "source_file": "stmt.pdf",
            }
        ])
        mock_auth.get_search_client.return_value = mock_search_client

        # Mock OpenAI client
        mock_openai = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "The monthly income is N500,000."
        mock_response.usage.total_tokens = 150
        mock_openai.chat.completions.create.return_value = mock_response
        mock_auth.get_openai_client.return_value = mock_openai

        result = rag_engine.answer_question(
            question="What is the monthly income?",
            branch_code="BR001",
            user_email="analyst@yourdomain.com",
            session_id="session-001",
            customer_id="CUST-001",
        )

        assert result["answer"] == "The monthly income is N500,000."
        assert result["tokens_used"] == 150
        assert result["session_id"] == "session-001"
        assert len(result["sources"]) == 1

    def test_answer_stores_conversation(
        self, rag_engine, mock_auth, mock_conversation_store
    ):
        """answer_question should store both user and assistant messages."""
        mock_search_client = MagicMock()
        mock_search_client.search.return_value = iter([])
        mock_auth.get_search_client.return_value = mock_search_client

        mock_openai = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "No documents found."
        mock_response.usage.total_tokens = 50
        mock_openai.chat.completions.create.return_value = mock_response
        mock_auth.get_openai_client.return_value = mock_openai

        rag_engine.answer_question(
            question="Test question",
            branch_code="BR001",
            user_email="analyst@yourdomain.com",
            session_id="session-002",
        )

        # Should store user message and assistant message
        assert mock_conversation_store.store_message.call_count == 2
        calls = mock_conversation_store.store_message.call_args_list
        assert calls[0][1]["role"] == "user"
        assert calls[1][1]["role"] == "assistant"


class TestBuildMessages:
    """Test cases for message array construction."""

    def test_messages_include_system_prompt(self, rag_engine):
        """Messages should start with system prompt containing context."""
        messages = rag_engine._build_messages(
            context="Some document context",
            history=[],
            question="Test question",
        )

        assert messages[0]["role"] == "system"
        assert "Some document context" in messages[0]["content"]

    def test_messages_include_history(self, rag_engine):
        """Messages should include conversation history."""
        history = [
            {"role": "user", "content": "Previous question"},
            {"role": "assistant", "content": "Previous answer"},
        ]

        messages = rag_engine._build_messages(
            context="Context",
            history=history,
            question="New question",
        )

        assert len(messages) == 4  # system + 2 history + current
        assert messages[1]["content"] == "Previous question"
        assert messages[2]["content"] == "Previous answer"

    def test_messages_end_with_user_question(self, rag_engine):
        """Messages should end with the current user question."""
        messages = rag_engine._build_messages(
            context="Context",
            history=[],
            question="What is the DTI?",
        )

        assert messages[-1]["role"] == "user"
        assert messages[-1]["content"] == "What is the DTI?"
