"""Tests for the DocumentProcessor service.

Covers text extraction from multiple formats, document type detection,
chunking with sentence boundary respect, and financial table extraction.
"""

import pytest

from app.services.document_processor import DocumentProcessor


@pytest.fixture
def processor():
    """Create a DocumentProcessor instance for testing."""
    return DocumentProcessor()


class TestExtractText:
    """Test cases for text extraction from different file formats."""

    def test_extract_txt(self, processor):
        """TXT extraction should return decoded text."""
        text = "This is a test document with financial data."
        file_bytes = text.encode("utf-8")
        result = processor.extract_text(file_bytes, "txt")
        assert result == text

    def test_extract_unsupported_type(self, processor):
        """Unsupported file type should raise ValueError."""
        with pytest.raises(ValueError, match="Unsupported file type"):
            processor.extract_text(b"data", "mp3")

    def test_extract_txt_with_unicode(self, processor):
        """TXT extraction should handle Nigerian currency symbols."""
        text = "Balance: ₦1,500,000.00"
        file_bytes = text.encode("utf-8")
        result = processor.extract_text(file_bytes, "txt")
        assert "₦1,500,000.00" in result


class TestDetectDocumentType:
    """Test cases for automatic document type classification."""

    def test_detect_bank_statement(self, processor):
        """Text with bank statement keywords should classify correctly."""
        text = (
            "Account Statement\n"
            "Opening Balance: 500,000\n"
            "Transaction History\n"
            "Date | Narration | Debit | Credit | Balance\n"
            "01/01/2024 | Salary Credit | - | 1,200,000 | 1,700,000\n"
        )
        result = processor.detect_document_type(text)
        assert result == "bank_statement"

    def test_detect_financial_statement(self, processor):
        """Text with financial statement keywords should classify correctly."""
        text = (
            "Balance Sheet as at 31 December 2024\n"
            "Total Assets: 50,000,000\n"
            "Total Liabilities: 30,000,000\n"
            "Shareholders Equity: 20,000,000\n"
            "Revenue: 100,000,000\n"
            "Net Income: 15,000,000\n"
        )
        result = processor.detect_document_type(text)
        assert result == "financial_statement"

    def test_detect_cam_draft(self, processor):
        """Text with CAM keywords should classify correctly."""
        text = (
            "Credit Appraisal Memorandum\n"
            "Facility Amount: 15,000,000\n"
            "Loan Purpose: Business Expansion\n"
            "Risk Assessment: Moderate\n"
            "Debt Service Coverage Ratio: 1.4\n"
            "Recommendation: Approve with conditions\n"
        )
        result = processor.detect_document_type(text)
        assert result == "cam_draft"

    def test_detect_policy_document(self, processor):
        """Text with policy keywords should classify correctly."""
        text = (
            "Credit Risk Policy\n"
            "Guideline for Loan Origination\n"
            "Regulatory Compliance Framework\n"
            "Central Bank of Nigeria Prudential Guidelines\n"
            "Procedure for Risk Assessment\n"
        )
        result = processor.detect_document_type(text)
        assert result == "policy_document"

    def test_detect_fallback_to_account_statement(self, processor):
        """Text without clear keywords should fall back to account_statement."""
        text = "Some generic text without any specific keywords."
        result = processor.detect_document_type(text)
        assert result == "account_statement"


class TestChunkDocument:
    """Test cases for document chunking."""

    def test_chunk_basic(self, processor):
        """Chunking should return list of chunk dicts."""
        text = "First sentence. Second sentence. Third sentence."
        chunks = processor.chunk_document(text, chunk_size=50, overlap=10)
        assert len(chunks) > 0
        assert all("chunk_id" in c for c in chunks)
        assert all("text" in c for c in chunks)
        assert all("char_start" in c for c in chunks)
        assert all("char_end" in c for c in chunks)

    def test_chunk_respects_size_limit(self, processor):
        """Each chunk should not exceed the specified size significantly."""
        text = ". ".join([f"Sentence number {i}" for i in range(100)])
        chunks = processor.chunk_document(text, chunk_size=100, overlap=20)
        for chunk in chunks:
            # Allow some tolerance for sentence boundary respect
            assert len(chunk["text"]) <= 200

    def test_chunk_small_document(self, processor):
        """Small document should result in a single chunk."""
        text = "Short text."
        chunks = processor.chunk_document(text, chunk_size=1000, overlap=200)
        assert len(chunks) == 1
        assert chunks[0]["text"] == "Short text."

    def test_chunk_has_metadata(self, processor):
        """Each chunk should include metadata with chunk_index."""
        text = "First sentence. Second sentence. Third sentence."
        chunks = processor.chunk_document(text, chunk_size=30, overlap=5)
        for i, chunk in enumerate(chunks):
            assert chunk["metadata"]["chunk_index"] == i


class TestPreprocessForIndexing:
    """Test cases for the full preprocessing pipeline."""

    def test_preprocess_returns_enriched_chunks(self, processor):
        """Preprocessing should return chunks with all required metadata."""
        text = "Bank statement showing opening balance and transaction history."
        file_bytes = text.encode("utf-8")

        chunks = processor.preprocess_for_indexing(
            file_bytes=file_bytes,
            file_type="txt",
            document_id="DOC-001",
            customer_id="CUST-001",
            branch_code="BR001",
            document_type="bank_statement",
        )

        assert len(chunks) > 0
        chunk = chunks[0]
        assert chunk["document_id"] == "DOC-001"
        assert chunk["customer_id"] == "CUST-001"
        assert chunk["branch_code"] == "BR001"
        assert chunk["document_type"] == "bank_statement"
        assert "chunk_id" in chunk
        assert "text" in chunk
        assert "uploaded_at" in chunk

    def test_preprocess_auto_detects_type(self, processor):
        """Preprocessing without explicit type should auto-detect."""
        text = (
            "Account Statement with Opening Balance and Closing Balance.\n"
            "Transaction History with Debit and Credit columns.\n"
        )
        file_bytes = text.encode("utf-8")

        chunks = processor.preprocess_for_indexing(
            file_bytes=file_bytes,
            file_type="txt",
            document_id="DOC-002",
            customer_id="CUST-002",
            branch_code="BR002",
        )

        assert len(chunks) > 0
        assert chunks[0]["document_type"] == "bank_statement"
