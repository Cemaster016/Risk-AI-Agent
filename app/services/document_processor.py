"""Document extraction and chunking service.

Handles extraction of text from multiple document formats (PDF, DOCX, TXT, XLSX),
automatic document type classification, sentence-boundary-aware chunking,
and financial table extraction from bank statements.
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Optional

import pdfplumber
from docx import Document as DocxDocument

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class DocumentProcessor:
    """Processes documents for extraction, classification, chunking, and indexing.

    Supports PDF, DOCX, TXT, and XLSX formats. Provides a full pipeline
    from raw file bytes to index-ready document chunks with metadata.
    """

    def __init__(self) -> None:
        """Initialise the document processor with application settings."""
        self._settings = get_settings()

    def extract_text(self, file_bytes: bytes, file_type: str) -> str:
        """Extract text content from a document file.

        Args:
            file_bytes: Raw bytes of the uploaded file.
            file_type: File extension indicating format.
                Supported: 'pdf', 'docx', 'txt', 'xlsx'.

        Returns:
            str: Extracted clean text content from the document.

        Raises:
            ValueError: If the file type is not supported.
        """
        file_type = file_type.lower().strip(".")

        if file_type == "pdf":
            return self._extract_pdf(file_bytes)
        elif file_type == "docx":
            return self._extract_docx(file_bytes)
        elif file_type == "txt":
            return file_bytes.decode("utf-8", errors="replace")
        elif file_type == "xlsx":
            return self._extract_xlsx(file_bytes)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def _extract_pdf(self, file_bytes: bytes) -> str:
        """Extract text from a PDF file using pdfplumber.

        Args:
            file_bytes: Raw PDF file bytes.

        Returns:
            str: Concatenated text from all pages.
        """
        text_parts = []
        with pdfplumber.open(BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
        return "\n\n".join(text_parts)

    def _extract_docx(self, file_bytes: bytes) -> str:
        """Extract text from a DOCX file using python-docx.

        Args:
            file_bytes: Raw DOCX file bytes.

        Returns:
            str: Concatenated paragraph text.
        """
        doc = DocxDocument(BytesIO(file_bytes))
        paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
        return "\n\n".join(paragraphs)

    def _extract_xlsx(self, file_bytes: bytes) -> str:
        """Extract text from an XLSX file preserving table structure.

        Args:
            file_bytes: Raw XLSX file bytes.

        Returns:
            str: Tab-separated text representation of all sheets.
        """
        try:
            from openpyxl import load_workbook
        except ImportError:
            logger.warning("openpyxl not installed, cannot process XLSX")
            return ""

        wb = load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
        text_parts = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            text_parts.append(f"=== Sheet: {sheet_name} ===")
            for row in ws.iter_rows(values_only=True):
                row_text = "\t".join(
                    str(cell) if cell is not None else "" for cell in row
                )
                if row_text.strip():
                    text_parts.append(row_text)

        wb.close()
        return "\n".join(text_parts)

    def detect_document_type(self, text: str) -> str:
        """Classify document type based on content keyword patterns.

        Args:
            text: Extracted text content of the document.

        Returns:
            str: One of 'bank_statement', 'financial_statement',
            'account_statement', 'cam_draft', or 'policy_document'.
        """
        text_lower = text.lower()

        # Bank statement patterns
        bank_patterns = [
            "opening balance", "closing balance", "debit", "credit",
            "transaction history", "account statement", "bank statement",
            "value date", "narration", "withdrawal", "deposit",
        ]
        bank_score = sum(1 for p in bank_patterns if p in text_lower)

        # Financial statement patterns
        financial_patterns = [
            "balance sheet", "income statement", "profit and loss",
            "total assets", "total liabilities", "shareholders equity",
            "revenue", "operating expenses", "net income", "cash flow",
        ]
        financial_score = sum(1 for p in financial_patterns if p in text_lower)

        # CAM patterns
        cam_patterns = [
            "credit appraisal", "loan purpose", "facility amount",
            "risk assessment", "recommendation", "debt service coverage",
            "loan to value", "debt to income", "cam", "appraisal memorandum",
        ]
        cam_score = sum(1 for p in cam_patterns if p in text_lower)

        # Policy document patterns
        policy_patterns = [
            "policy", "guideline", "procedure", "compliance",
            "regulatory", "central bank", "prudential", "framework",
        ]
        policy_score = sum(1 for p in policy_patterns if p in text_lower)

        scores = {
            "bank_statement": bank_score,
            "financial_statement": financial_score,
            "cam_draft": cam_score,
            "policy_document": policy_score,
        }

        best_type = max(scores, key=scores.get)
        if scores[best_type] == 0:
            return "account_statement"  # Default fallback
        return best_type

    def chunk_document(
        self,
        text: str,
        chunk_size: Optional[int] = None,
        overlap: Optional[int] = None,
    ) -> list[dict]:
        """Split text into overlapping chunks respecting sentence boundaries.

        Args:
            text: Full document text to chunk.
            chunk_size: Maximum characters per chunk. Defaults to config value.
            overlap: Number of overlapping characters between chunks.
                Defaults to config value.

        Returns:
            list[dict]: List of chunk dictionaries containing:
                - chunk_id: Unique identifier for the chunk
                - text: The chunk text content
                - char_start: Starting character position in original
                - char_end: Ending character position in original
                - metadata: Additional chunk metadata
        """
        chunk_size = chunk_size or self._settings.chunk_size
        overlap = overlap or self._settings.chunk_overlap

        # Split into sentences
        sentences = re.split(r"(?<=[.!?])\s+", text)

        chunks = []
        current_chunk = ""
        current_start = 0
        char_position = 0

        for sentence in sentences:
            if len(current_chunk) + len(sentence) + 1 > chunk_size and current_chunk:
                chunks.append({
                    "chunk_id": str(uuid.uuid4()),
                    "text": current_chunk.strip(),
                    "char_start": current_start,
                    "char_end": current_start + len(current_chunk.strip()),
                    "metadata": {"chunk_index": len(chunks)},
                })
                # Handle overlap — keep last part of current chunk
                overlap_text = current_chunk[-overlap:] if overlap > 0 else ""
                current_start = char_position - len(overlap_text)
                current_chunk = overlap_text

            current_chunk += (" " if current_chunk else "") + sentence
            char_position += len(sentence) + 1

        # Add final chunk
        if current_chunk.strip():
            chunks.append({
                "chunk_id": str(uuid.uuid4()),
                "text": current_chunk.strip(),
                "char_start": current_start,
                "char_end": current_start + len(current_chunk.strip()),
                "metadata": {"chunk_index": len(chunks)},
            })

        logger.info("Document chunked into %d pieces", len(chunks))
        return chunks

    def extract_financial_tables(self, file_bytes: bytes) -> list[dict]:
        """Extract tabular financial data from bank statements.

        Identifies debit/credit columns, balances, and dates from
        PDF bank statements. Returns structured transaction records.

        Args:
            file_bytes: Raw PDF file bytes of the bank statement.

        Returns:
            list[dict]: List of transaction dictionaries containing:
                - date: Transaction date string
                - narration: Transaction description
                - debit: Debit amount or None
                - credit: Credit amount or None
                - balance: Running balance or None
        """
        transactions = []

        try:
            with pdfplumber.open(BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    tables = page.extract_tables()
                    for table in tables:
                        if not table or len(table) < 2:
                            continue

                        # Identify header row
                        header = [
                            str(cell).lower().strip() if cell else ""
                            for cell in table[0]
                        ]

                        # Map column indices
                        col_map = self._map_table_columns(header)
                        if not col_map:
                            continue

                        # Extract data rows
                        for row in table[1:]:
                            if not row or all(cell is None for cell in row):
                                continue
                            transaction = self._parse_transaction_row(
                                row, col_map
                            )
                            if transaction:
                                transactions.append(transaction)

        except Exception as e:
            logger.error("Failed to extract financial tables: %s", str(e))

        logger.info("Extracted %d transactions", len(transactions))
        return transactions

    def _map_table_columns(self, header: list[str]) -> Optional[dict]:
        """Map table header columns to expected fields.

        Args:
            header: List of lowercase header cell values.

        Returns:
            dict mapping field names to column indices, or None if
            the table doesn't appear to be a financial table.
        """
        col_map = {}
        for idx, col in enumerate(header):
            if any(kw in col for kw in ["date", "value date", "trans date"]):
                col_map["date"] = idx
            elif any(kw in col for kw in ["narration", "description", "particular"]):
                col_map["narration"] = idx
            elif any(kw in col for kw in ["debit", "withdrawal", "dr"]):
                col_map["debit"] = idx
            elif any(kw in col for kw in ["credit", "deposit", "cr"]):
                col_map["credit"] = idx
            elif any(kw in col for kw in ["balance", "closing"]):
                col_map["balance"] = idx

        # Must have at least date and one amount column
        if "date" not in col_map:
            return None
        if "debit" not in col_map and "credit" not in col_map:
            return None
        return col_map

    def _parse_transaction_row(
        self, row: list, col_map: dict
    ) -> Optional[dict]:
        """Parse a single transaction row using column mapping.

        Args:
            row: List of cell values from the table row.
            col_map: Column name to index mapping.

        Returns:
            dict with transaction data, or None if row is invalid.
        """
        try:
            transaction = {
                "date": str(row[col_map["date"]]) if "date" in col_map else None,
                "narration": (
                    str(row[col_map["narration"]])
                    if "narration" in col_map
                    else ""
                ),
                "debit": self._parse_amount(
                    row[col_map["debit"]] if "debit" in col_map else None
                ),
                "credit": self._parse_amount(
                    row[col_map["credit"]] if "credit" in col_map else None
                ),
                "balance": self._parse_amount(
                    row[col_map["balance"]] if "balance" in col_map else None
                ),
            }
            if transaction["date"]:
                return transaction
        except (IndexError, TypeError):
            pass
        return None

    def _parse_amount(self, value) -> Optional[float]:
        """Parse a currency amount string to float.

        Handles Nigerian currency formats: ₦1,000,000 / N1,000,000.

        Args:
            value: Raw cell value to parse.

        Returns:
            float amount or None if not parseable.
        """
        if value is None:
            return None
        text = str(value).strip()
        if not text or text == "-":
            return None
        # Remove currency symbols and commas
        cleaned = re.sub(r"[₦N,\s]", "", text)
        try:
            return float(cleaned)
        except ValueError:
            return None

    def preprocess_for_indexing(
        self,
        file_bytes: bytes,
        file_type: str,
        document_id: str,
        customer_id: str,
        branch_code: str,
        document_type: Optional[str] = None,
    ) -> list[dict]:
        """Full preprocessing pipeline: extract, detect type, chunk, add metadata.

        Args:
            file_bytes: Raw file bytes.
            file_type: File extension (pdf, docx, txt, xlsx).
            document_id: Unique identifier for the document.
            customer_id: Customer this document belongs to.
            branch_code: Branch code for data governance.
            document_type: Optional override for document type detection.

        Returns:
            list[dict]: List of chunks ready for Azure AI Search indexing,
            each containing text, metadata, and identifiers.
        """
        # Extract text
        text = self.extract_text(file_bytes, file_type)

        # Detect or use provided document type
        detected_type = document_type or self.detect_document_type(text)

        # Chunk the document
        chunks = self.chunk_document(text)

        # Enrich chunks with metadata for indexing
        indexed_chunks = []
        for chunk in chunks:
            indexed_chunks.append({
                "chunk_id": chunk["chunk_id"],
                "document_id": document_id,
                "customer_id": customer_id,
                "branch_code": branch_code,
                "document_type": detected_type,
                "text": chunk["text"],
                "char_start": chunk["char_start"],
                "char_end": chunk["char_end"],
                "source_file": document_id,
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            })

        logger.info(
            "Preprocessed document %s: type=%s, chunks=%d",
            document_id,
            detected_type,
            len(indexed_chunks),
        )
        return indexed_chunks
