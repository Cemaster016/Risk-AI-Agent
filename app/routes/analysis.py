"""Document analysis API endpoints.

Provides endpoints for document Q&A, file upload and indexing,
financial ratio calculations, and bank statement analysis.
All endpoints enforce RBAC via the access control service.
"""

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.core.config import get_settings
from app.models.request_models import (
    BankStatementAnalysisRequest,
    DocumentAnalysisRequest,
    FinancialRatioRequest,
)
from app.models.response_models import (
    AnalysisResponse,
    DocumentUploadResponse,
    FinancialRatioResponse,
    SourceDocument,
)
from app.services.access_control import AccessController
from app.services.document_processor import DocumentProcessor
from app.services.financial_calculator import FinancialCalculator
from app.services.rag_engine import RAGEngine

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analysis", tags=["Analysis"])

# Service instances
settings = get_settings()
access_control = AccessController()
rag_engine = RAGEngine()
document_processor = DocumentProcessor()
financial_calculator = FinancialCalculator()


@router.post("/ask", response_model=AnalysisResponse)
async def ask_question(request: DocumentAnalysisRequest) -> AnalysisResponse:
    """Submit a question about customer documents.

    Verifies user access, searches relevant documents within the
    user's branch scope, and generates an AI-powered answer with
    source citations.

    Args:
        request: DocumentAnalysisRequest with question and context.

    Returns:
        AnalysisResponse with answer, sources, and metadata.

    Raises:
        HTTPException: 403 if access denied, 500 on processing error.
    """
    # Verify access
    access_control.verify_access(
        user_email=request.user_email,
        branch_code=request.branch_code,
        customer_id=request.customer_id,
    )

    try:
        result = rag_engine.answer_question(
            question=request.question,
            branch_code=request.branch_code,
            user_email=request.user_email,
            session_id=request.session_id,
            customer_id=request.customer_id,
            document_type=request.document_type,
        )

        sources = [
            SourceDocument(
                document_id=s.get("document_id", ""),
                document_type=s.get("document_type", ""),
                source_file=s.get("source_file", ""),
                relevance_score=s.get("relevance_score", 0.0),
            )
            for s in result.get("sources", [])
        ]

        return AnalysisResponse(
            answer=result["answer"],
            sources=sources,
            session_id=result["session_id"],
            tokens_used=result["tokens_used"],
            processing_time_ms=result.get("processing_time_ms", 0),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Analysis failed: %s", str(e))
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    customer_id: str = Form(...),
    branch_code: str = Form(...),
    document_type: str = Form(...),
    uploaded_by: str = Form(...),
) -> DocumentUploadResponse:
    """Upload and index a document for RAG retrieval.

    Validates file type and size, extracts text, chunks the document,
    and indexes chunks in Azure AI Search with branch-scoped metadata.

    Args:
        file: The uploaded document file.
        customer_id: Customer this document belongs to.
        branch_code: Branch code for data governance.
        document_type: Classification of the document.
        uploaded_by: Email of the uploading user.

    Returns:
        DocumentUploadResponse with indexing results.

    Raises:
        HTTPException: 400 for invalid file, 403 if access denied,
        500 on processing error.
    """
    # Verify access
    access_control.verify_access(
        user_email=uploaded_by,
        branch_code=branch_code,
        customer_id=customer_id,
    )

    # Validate file type
    allowed_types = {"pdf", "docx", "xlsx", "txt"}
    file_extension = ""
    if file.filename:
        file_extension = file.filename.rsplit(".", 1)[-1].lower()
    if file_extension not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file_extension}. Allowed: {', '.join(allowed_types)}",
        )

    # Validate file size
    max_size_bytes = settings.max_document_size_mb * 1024 * 1024
    file_bytes = await file.read()
    if len(file_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum size of {settings.max_document_size_mb}MB.",
        )

    try:
        document_id = str(uuid.uuid4())

        # Process and chunk
        chunks = document_processor.preprocess_for_indexing(
            file_bytes=file_bytes,
            file_type=file_extension,
            document_id=document_id,
            customer_id=customer_id,
            branch_code=branch_code,
            document_type=document_type,
        )

        # Index documents
        from indexer.document_indexer import DocumentIndexer

        indexer = DocumentIndexer()
        index_result = indexer.index_documents(chunks)

        # Detect document type from content
        text = document_processor.extract_text(file_bytes, file_extension)
        detected_type = document_processor.detect_document_type(text)

        return DocumentUploadResponse(
            document_id=document_id,
            status="indexed",
            chunks_indexed=index_result.get("indexed", len(chunks)),
            document_type_detected=detected_type,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Upload processing failed: %s", str(e))
        raise HTTPException(
            status_code=500, detail=f"Document processing failed: {str(e)}"
        )


@router.post("/calculate-ratios", response_model=FinancialRatioResponse)
async def calculate_ratios(request: FinancialRatioRequest) -> FinancialRatioResponse:
    """Calculate DTI, DSCR, and LTV financial ratios.

    Computes all three credit risk ratios from the provided values
    and returns risk band classifications with interpretations.

    Args:
        request: FinancialRatioRequest with financial figures.

    Returns:
        FinancialRatioResponse with all ratio calculations.
    """
    result = financial_calculator.calculate_all_ratios(
        monthly_debt=request.monthly_debt,
        gross_income=request.gross_income,
        net_operating_income=request.net_operating_income,
        debt_service=request.debt_service,
        loan_amount=request.loan_amount,
        property_value=request.property_value,
        proposed_monthly_payment=request.proposed_monthly_payment,
    )

    return FinancialRatioResponse(
        dti=result["dti"],
        dscr=result["dscr"],
        ltv=result["ltv"],
        overall_risk=result["overall_risk"],
        summary=result["summary"],
        calculated_at=datetime.now(timezone.utc).isoformat(),
    )


@router.post("/bank-statement", response_model=AnalysisResponse)
async def analyse_bank_statement(
    request: BankStatementAnalysisRequest,
) -> AnalysisResponse:
    """Analyse bank statements for a customer.

    Fetches bank statement documents, extracts transaction data,
    and generates a structured summary via the RAG pipeline.

    Args:
        request: BankStatementAnalysisRequest with customer context.

    Returns:
        AnalysisResponse with structured bank statement summary.

    Raises:
        HTTPException: 403 if access denied, 500 on processing error.
    """
    # Verify access
    access_control.verify_access(
        user_email=request.user_email,
        branch_code=request.branch_code,
        customer_id=request.customer_id,
    )

    try:
        prompt = (
            "Analyse the bank statements for this customer. Provide:\n"
            "1. Average monthly inflows and outflows\n"
            "2. Salary/regular credit identification\n"
            "3. Irregular or concerning transactions\n"
            "4. Average closing balance trend\n"
            "5. Overall assessment of account conduct"
        )

        result = rag_engine.answer_question(
            question=prompt,
            branch_code=request.branch_code,
            user_email=request.user_email,
            session_id=request.session_id,
            customer_id=request.customer_id,
            document_type="bank_statement",
        )

        sources = [
            SourceDocument(
                document_id=s.get("document_id", ""),
                document_type=s.get("document_type", ""),
                source_file=s.get("source_file", ""),
                relevance_score=s.get("relevance_score", 0.0),
            )
            for s in result.get("sources", [])
        ]

        return AnalysisResponse(
            answer=result["answer"],
            sources=sources,
            session_id=result["session_id"],
            tokens_used=result["tokens_used"],
            processing_time_ms=result.get("processing_time_ms", 0),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Bank statement analysis failed: %s", str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Bank statement analysis failed: {str(e)}",
        )
