"""CAM (Credit Appraisal Memorandum) API endpoints.

Provides endpoints for CAM generation, download as Word document,
and retrieval of CAM history for a customer.
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings
from app.models.request_models import CAMGenerationRequest
from app.models.response_models import CAMResponse
from app.services.access_control import AccessController
from app.services.cam_generator import CAMGenerator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cam", tags=["CAM"])

# Service instances
settings = get_settings()
access_control = AccessController()
auth_helper = AzureAuthHelper()
cam_generator = CAMGenerator(auth_helper=auth_helper)


@router.post("/generate", response_model=CAMResponse)
async def generate_cam(request: CAMGenerationRequest) -> CAMResponse:
    """Generate a Credit Appraisal Memorandum for a customer.

    Verifies user access, then triggers the full CAM generation
    pipeline including document analysis, ratio calculations,
    and narrative generation.

    Args:
        request: CAMGenerationRequest with loan and customer details.

    Returns:
        CAMResponse with complete CAM data and reference.

    Raises:
        HTTPException: 403 if access denied, 500 on generation error.
    """
    # Verify access
    access_control.verify_access(
        user_email=request.user_email,
        branch_code=request.branch_code,
        customer_id=request.customer_id,
    )

    try:
        cam_data = cam_generator.generate_cam(
            customer_id=request.customer_id,
            branch_code=request.branch_code,
            user_email=request.user_email,
            session_id=request.session_id,
            loan_purpose=request.loan_purpose,
            loan_amount=request.loan_amount,
            loan_tenure_months=request.loan_tenure_months,
        )

        return CAMResponse(
            cam_reference=cam_data["cam_reference"],
            cam_data=cam_data,
            download_url=f"/cam/download/{cam_data['cam_reference']}",
            generated_at=cam_data["generated_at"],
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("CAM generation failed: %s", str(e))
        raise HTTPException(
            status_code=500, detail=f"CAM generation failed: {str(e)}"
        )


@router.get("/download/{cam_reference}")
async def download_cam(cam_reference: str) -> Response:
    """Download a generated CAM as a Word document.

    Retrieves the CAM data from CosmosDB and formats it as a
    professional Word document for download.

    Args:
        cam_reference: Unique CAM reference identifier.

    Returns:
        Word document file response.

    Raises:
        HTTPException: 404 if CAM not found, 500 on generation error.
    """
    try:
        # Retrieve CAM from CosmosDB
        client = auth_helper.get_cosmos_client()
        database = client.get_database_client(settings.cosmos_database)
        container = database.get_container_client("CAMHistory")

        query = "SELECT * FROM c WHERE c.cam_reference = @ref"
        parameters = [{"name": "@ref", "value": cam_reference}]

        items = list(
            container.query_items(
                query=query,
                parameters=parameters,
                enable_cross_partition_query=True,
            )
        )

        if not items:
            raise HTTPException(
                status_code=404,
                detail=f"CAM {cam_reference} not found.",
            )

        cam_data = items[0]

        # Generate Word document
        docx_bytes = cam_generator.format_cam_as_docx(cam_data)

        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{cam_reference}.docx"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("CAM download failed: %s", str(e))
        raise HTTPException(
            status_code=500, detail=f"CAM download failed: {str(e)}"
        )


@router.get("/history/{customer_id}")
async def get_cam_history(
    customer_id: str,
    branch_code: str = Query(..., description="Branch code for access verification"),
    user_email: str = Query(..., description="Email of requesting user"),
) -> list[dict]:
    """Retrieve CAM generation history for a customer.

    Returns a list of previously generated CAMs for the specified
    customer, scoped to the user's branch access.

    Args:
        customer_id: Customer to retrieve CAM history for.
        branch_code: Branch code for RBAC verification.
        user_email: Email of the requesting user.

    Returns:
        list[dict]: List of CAM summary records.

    Raises:
        HTTPException: 403 if access denied, 500 on retrieval error.
    """
    # Verify access
    access_control.verify_access(
        user_email=user_email,
        branch_code=branch_code,
        customer_id=customer_id,
    )

    try:
        client = auth_helper.get_cosmos_client()
        database = client.get_database_client(settings.cosmos_database)
        container = database.get_container_client("CAMHistory")

        query = (
            "SELECT c.cam_reference, c.generated_at, c.loan_request, "
            "c.financial_analysis.overall_risk, c.recommendation "
            "FROM c WHERE c.customer_id = @customer_id "
            "AND c.branch_code = @branch_code "
            "ORDER BY c.generated_at DESC"
        )
        parameters = [
            {"name": "@customer_id", "value": customer_id},
            {"name": "@branch_code", "value": branch_code},
        ]

        items = list(
            container.query_items(
                query=query,
                parameters=parameters,
                enable_cross_partition_query=True,
            )
        )

        return items
    except HTTPException:
        raise
    except Exception as e:
        logger.error("CAM history retrieval failed: %s", str(e))
        raise HTTPException(
            status_code=500, detail=f"CAM history retrieval failed: {str(e)}"
        )
