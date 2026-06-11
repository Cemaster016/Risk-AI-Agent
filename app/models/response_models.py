"""Pydantic v2 response models for the Risk AI Agent API.

Defines validated response schemas for all API endpoints including
analysis results, document uploads, financial ratios, CAM outputs,
health checks, and error responses.
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    """Reference to a source document used in an answer."""

    document_id: str = Field(..., description="Unique document identifier.")
    document_type: str = Field(..., description="Type of the source document.")
    source_file: str = Field(..., description="Source file name or reference.")
    relevance_score: float = Field(..., description="Search relevance score.")


class AnalysisResponse(BaseModel):
    """Response schema for document analysis question-answering.

    Returned by POST /analysis/ask with the generated answer,
    source citations, and usage metadata.
    """

    answer: str = Field(
        ..., description="Generated answer based on document context."
    )
    sources: list[SourceDocument] = Field(
        default_factory=list,
        description="List of source documents referenced in the answer.",
    )
    session_id: str = Field(
        ..., description="Conversation session identifier."
    )
    tokens_used: int = Field(
        ..., description="Total tokens consumed by the LLM call."
    )
    processing_time_ms: int = Field(
        ..., description="Total processing time in milliseconds."
    )


class DocumentUploadResponse(BaseModel):
    """Response schema for document upload operations.

    Returned after successful document processing and indexing.
    """

    document_id: str = Field(
        ..., description="Assigned unique document identifier."
    )
    status: str = Field(
        ..., description="Upload processing status.",
        examples=["indexed"],
    )
    chunks_indexed: int = Field(
        ..., description="Number of document chunks indexed."
    )
    document_type_detected: str = Field(
        ..., description="Detected or confirmed document type."
    )


class RatioDetail(BaseModel):
    """Detail for a single financial ratio calculation."""

    ratio_value: Optional[float] = Field(None, description="Calculated ratio value.")
    percentage: Optional[str] = Field(None, description="Formatted percentage string.")
    risk_band: str = Field(..., description="Risk band classification.")
    interpretation: str = Field(..., description="Human-readable interpretation.")
    formula_breakdown: str = Field(..., description="Step-by-step formula calculation.")


class FinancialRatioResponse(BaseModel):
    """Response schema for financial ratio calculations.

    Contains DTI, DSCR, and LTV calculations with risk assessments.
    """

    dti: dict = Field(..., description="Debt-to-Income ratio result.")
    dscr: dict = Field(..., description="Debt Service Coverage Ratio result.")
    ltv: dict = Field(..., description="Loan-to-Value ratio result.")
    overall_risk: str = Field(..., description="Combined risk assessment.")
    summary: str = Field(..., description="Overall risk summary narrative.")
    calculated_at: str = Field(
        ..., description="ISO timestamp of calculation."
    )


class CAMResponse(BaseModel):
    """Response schema for CAM generation operations.

    Contains the complete CAM data structure and optional download URL.
    """

    cam_reference: str = Field(
        ..., description="Unique CAM reference identifier."
    )
    cam_data: dict = Field(
        ..., description="Complete CAM data dictionary."
    )
    download_url: Optional[str] = Field(
        default=None, description="URL to download CAM as Word document."
    )
    generated_at: str = Field(
        ..., description="ISO timestamp of CAM generation."
    )


class ServiceStatus(BaseModel):
    """Status of an individual Azure service dependency."""

    status: str = Field(..., description="Service status: healthy or unhealthy.")
    latency_ms: Optional[int] = Field(
        None, description="Response latency in milliseconds."
    )


class HealthResponse(BaseModel):
    """Response schema for health check endpoint.

    Reports the status of the application and all Azure service
    dependencies.
    """

    status: str = Field(
        ..., description="Overall application status.",
        examples=["healthy"],
    )
    version: str = Field(
        ..., description="Application version string.",
        examples=["1.0.0"],
    )
    services: dict[str, ServiceStatus] = Field(
        ..., description="Per-service health status."
    )


class ErrorResponse(BaseModel):
    """Standard error response schema.

    Used for all HTTP error responses to provide consistent
    error formatting across the API.
    """

    error: str = Field(..., description="Error type or category.")
    detail: str = Field(..., description="Detailed error message.")
    code: int = Field(..., description="HTTP status code.")
