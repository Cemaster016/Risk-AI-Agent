"""Pydantic v2 request models for the Risk AI Agent API.

Defines validated request schemas for all API endpoints including
document analysis, upload, CAM generation, and financial calculations.
"""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class DocumentAnalysisRequest(BaseModel):
    """Request schema for document analysis question-answering.

    Used by POST /analysis/ask to submit a question about
    customer documents within the user's branch scope.
    """

    session_id: str = Field(
        ...,
        description="Unique session identifier for conversation continuity.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )
    question: str = Field(
        ...,
        min_length=5,
        max_length=2000,
        description="Natural language question about customer documents.",
        examples=["Summarise the last 6 months of bank transactions for this customer"],
    )
    customer_id: str = Field(
        ...,
        description="Unique customer identifier.",
        examples=["CUST-001"],
    )
    document_type: Optional[str] = Field(
        default=None,
        description="Optional filter for specific document type.",
        examples=["bank_statement", "financial_statement"],
    )
    branch_code: str = Field(
        ...,
        description="Branch code of the requesting user.",
        examples=["BR001"],
    )
    user_email: str = Field(
        ...,
        description="Email of the analyst making the request.",
        examples=["analyst@yourdomain.com"],
    )

    @field_validator("document_type")
    @classmethod
    def validate_document_type(cls, v: Optional[str]) -> Optional[str]:
        """Validate document type is one of the allowed values."""
        allowed = {
            "bank_statement", "financial_statement",
            "account_statement", "cam_draft", "policy_document",
        }
        if v is not None and v not in allowed:
            raise ValueError(
                f"document_type must be one of: {', '.join(sorted(allowed))}"
            )
        return v


class DocumentUploadMetadata(BaseModel):
    """Metadata schema for document upload operations.

    Accompanies the multipart file upload with classification
    and ownership information.
    """

    customer_id: str = Field(
        ...,
        description="Customer this document belongs to.",
        examples=["CUST-001"],
    )
    branch_code: str = Field(
        ...,
        description="Branch code for data governance scoping.",
        examples=["BR001"],
    )
    document_type: str = Field(
        ...,
        description="Type classification of the document.",
        examples=["bank_statement"],
    )
    uploaded_by: str = Field(
        ...,
        description="Email of the user uploading the document.",
        examples=["analyst@yourdomain.com"],
    )

    @field_validator("document_type")
    @classmethod
    def validate_document_type(cls, v: str) -> str:
        """Validate document type is one of the allowed values."""
        allowed = {
            "bank_statement", "financial_statement",
            "account_statement", "cam_draft", "policy_document",
        }
        if v not in allowed:
            raise ValueError(
                f"document_type must be one of: {', '.join(sorted(allowed))}"
            )
        return v


class CAMGenerationRequest(BaseModel):
    """Request schema for CAM (Credit Appraisal Memorandum) generation.

    Used by POST /cam/generate to initiate automated CAM creation.
    """

    customer_id: str = Field(
        ...,
        description="Unique customer identifier.",
        examples=["CUST-001"],
    )
    branch_code: str = Field(
        ...,
        description="Branch code for RBAC scoping.",
        examples=["BR001"],
    )
    user_email: str = Field(
        ...,
        description="Email of the analyst requesting CAM generation.",
        examples=["analyst@yourdomain.com"],
    )
    session_id: str = Field(
        ...,
        description="Conversation session identifier.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )
    loan_purpose: str = Field(
        ...,
        min_length=5,
        max_length=500,
        description="Purpose of the loan facility.",
        examples=["Business expansion — additional working capital"],
    )
    loan_amount: float = Field(
        ...,
        gt=0,
        description="Requested loan amount in Naira.",
        examples=[15000000.0],
    )
    loan_tenure_months: int = Field(
        ...,
        gt=0,
        le=360,
        description="Loan tenure in months.",
        examples=[36],
    )


class FinancialRatioRequest(BaseModel):
    """Request schema for financial ratio calculations.

    Used by POST /analysis/calculate-ratios to compute DTI, DSCR, and LTV.
    """

    monthly_debt: float = Field(
        ...,
        ge=0,
        description="Total monthly debt payments in Naira.",
        examples=[150000.0],
    )
    gross_income: float = Field(
        ...,
        ge=0,
        description="Gross monthly income in Naira.",
        examples=[500000.0],
    )
    net_operating_income: float = Field(
        ...,
        ge=0,
        description="Net operating income for DSCR calculation.",
        examples=[800000.0],
    )
    debt_service: float = Field(
        ...,
        ge=0,
        description="Total debt service for DSCR calculation.",
        examples=[600000.0],
    )
    loan_amount: float = Field(
        ...,
        ge=0,
        description="Loan amount for LTV calculation.",
        examples=[15000000.0],
    )
    property_value: float = Field(
        ...,
        ge=0,
        description="Property/collateral value for LTV calculation.",
        examples=[25000000.0],
    )
    proposed_monthly_payment: float = Field(
        default=0.0,
        ge=0,
        description="Proposed monthly payment for the new facility.",
        examples=[450000.0],
    )


class BankStatementAnalysisRequest(BaseModel):
    """Request schema for bank statement analysis.

    Used by POST /analysis/bank-statement to analyse a customer's
    bank transaction history.
    """

    session_id: str = Field(
        ...,
        description="Conversation session identifier.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )
    customer_id: str = Field(
        ...,
        description="Customer whose bank statements to analyse.",
        examples=["CUST-001"],
    )
    branch_code: str = Field(
        ...,
        description="Branch code for RBAC scoping.",
        examples=["BR001"],
    )
    user_email: str = Field(
        ...,
        description="Email of the requesting analyst.",
        examples=["analyst@yourdomain.com"],
    )
