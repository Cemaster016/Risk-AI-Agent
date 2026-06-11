"""CAM (Credit Appraisal Memorandum) generation service.

Generates structured Credit Appraisal Memorandums by combining document
analysis, financial ratio calculations, and LLM-powered narrative
generation. Outputs both structured data and formatted Word documents.
"""

import logging
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Optional

from docx import Document as DocxDocument
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings
from app.services.financial_calculator import FinancialCalculator
from app.services.rag_engine import RAGEngine

logger = logging.getLogger(__name__)


class CAMGenerator:
    """Generates Credit Appraisal Memorandums from customer documents.

    Combines RAG-based document analysis with financial ratio calculations
    to produce comprehensive, structured CAM reports. Supports output
    as both structured dict and formatted Word document.
    """

    def __init__(
        self,
        auth_helper: Optional[AzureAuthHelper] = None,
        rag_engine: Optional[RAGEngine] = None,
    ) -> None:
        """Initialise the CAM generator.

        Args:
            auth_helper: Optional AzureAuthHelper instance.
            rag_engine: Optional RAGEngine instance for document search.
        """
        self._settings = get_settings()
        self._auth = auth_helper or AzureAuthHelper()
        self._rag = rag_engine or RAGEngine(self._auth)
        self._calculator = FinancialCalculator()

    def generate_cam(
        self,
        customer_id: str,
        branch_code: str,
        user_email: str,
        session_id: str,
        loan_purpose: str,
        loan_amount: float,
        loan_tenure_months: int,
    ) -> dict:
        """Generate a complete Credit Appraisal Memorandum.

        Pipeline:
        1. Search all documents for customer (branch-scoped)
        2. Extract financial data from bank and financial statements
        3. Calculate DTI, DSCR, LTV using FinancialCalculator
        4. Call Azure OpenAI to generate structured CAM narrative
        5. Return complete CAM dictionary

        Args:
            customer_id: Unique customer identifier.
            branch_code: Branch code for RBAC scoping.
            user_email: Email of the analyst generating the CAM.
            session_id: Conversation session identifier.
            loan_purpose: Purpose of the loan facility.
            loan_amount: Requested loan amount in Naira.
            loan_tenure_months: Loan tenure in months.

        Returns:
            dict: Complete CAM structure with all analysis sections.
        """
        cam_reference = f"CAM-{uuid.uuid4().hex[:8].upper()}"
        generated_at = datetime.now(timezone.utc).isoformat()

        logger.info(
            "Generating CAM %s for customer %s", cam_reference, customer_id
        )

        # Step 1: Search all customer documents
        bank_results = self._rag.search_documents(
            query="bank statement transactions income credits debits balance",
            branch_code=branch_code,
            customer_id=customer_id,
            document_type="bank_statement",
            top_k=10,
        )

        financial_results = self._rag.search_documents(
            query="financial statement income revenue expenses profit loss",
            branch_code=branch_code,
            customer_id=customer_id,
            document_type="financial_statement",
            top_k=10,
        )

        # Step 2: Extract financial figures from context
        all_text = " ".join(
            [r["text"] for r in bank_results + financial_results]
        )
        extracted = self._calculator.extract_figures_from_text(all_text)

        # Step 3: Calculate ratios with extracted or default values
        monthly_income = extracted["monthly_income"]["value"] or 0.0
        monthly_expenses = extracted["monthly_expenses"]["value"] or 0.0
        noi = extracted["net_operating_income"]["value"] or 0.0
        debt_service_val = extracted["debt_service"]["value"] or 0.0
        property_val = extracted["property_value"]["value"] or 0.0

        # Estimate monthly payment for proposed facility
        proposed_monthly = loan_amount / loan_tenure_months if loan_tenure_months > 0 else 0.0

        ratios = self._calculator.calculate_all_ratios(
            monthly_debt=monthly_expenses,
            gross_income=monthly_income,
            net_operating_income=noi,
            debt_service=debt_service_val if debt_service_val > 0 else proposed_monthly,
            loan_amount=loan_amount,
            property_value=property_val if property_val > 0 else loan_amount * 1.5,
            proposed_monthly_payment=proposed_monthly,
        )

        # Step 4: Generate narrative via LLM
        narrative = self._generate_narrative(
            customer_id=customer_id,
            loan_purpose=loan_purpose,
            loan_amount=loan_amount,
            loan_tenure_months=loan_tenure_months,
            bank_context=self._rag.build_context(bank_results),
            financial_context=self._rag.build_context(financial_results),
            ratios=ratios,
            branch_code=branch_code,
            user_email=user_email,
            session_id=session_id,
        )

        # Step 5: Analyse bank statement patterns
        bank_analysis = self._analyse_bank_patterns(bank_results)

        # Identify data gaps
        data_gaps = self._identify_data_gaps(
            extracted, bank_results, financial_results
        )

        # Build CAM output
        cam = {
            "cam_reference": cam_reference,
            "generated_at": generated_at,
            "customer_id": customer_id,
            "branch_code": branch_code,
            "loan_request": {
                "purpose": loan_purpose,
                "amount": loan_amount,
                "amount_formatted": f"₦{loan_amount:,.2f}",
                "tenure_months": loan_tenure_months,
                "tenure_years": round(loan_tenure_months / 12, 1),
            },
            "applicant_summary": narrative.get("applicant_summary", ""),
            "financial_analysis": {
                "income_assessment": narrative.get("income_assessment", ""),
                "dti": ratios["dti"],
                "dscr": ratios["dscr"],
                "ltv": ratios["ltv"],
                "overall_risk": ratios["overall_risk"],
            },
            "bank_statement_analysis": bank_analysis,
            "recommendation": narrative.get("recommendation", ""),
            "conditions": narrative.get("conditions", []),
            "data_gaps": data_gaps,
            "analyst_notes": narrative.get("analyst_notes", ""),
        }

        logger.info("CAM %s generated successfully", cam_reference)
        return cam

    def _generate_narrative(
        self,
        customer_id: str,
        loan_purpose: str,
        loan_amount: float,
        loan_tenure_months: int,
        bank_context: str,
        financial_context: str,
        ratios: dict,
        branch_code: str,
        user_email: str,
        session_id: str,
    ) -> dict:
        """Generate CAM narrative sections using Azure OpenAI.

        Args:
            customer_id: Customer identifier.
            loan_purpose: Purpose of the loan.
            loan_amount: Loan amount requested.
            loan_tenure_months: Tenure in months.
            bank_context: Bank statement context text.
            financial_context: Financial statement context text.
            ratios: Calculated financial ratios.
            branch_code: Branch code for context.
            user_email: Analyst email.
            session_id: Session identifier.

        Returns:
            dict: Narrative sections for the CAM.
        """
        prompt = f"""Generate a Credit Appraisal Memorandum narrative for:
Customer: {customer_id}
Loan Purpose: {loan_purpose}
Loan Amount: ₦{loan_amount:,.2f}
Tenure: {loan_tenure_months} months

Financial Ratios:
- DTI: {ratios['dti'].get('dti_percentage', 'N/A')} ({ratios['dti'].get('risk_band', 'N/A')})
- DSCR: {ratios['dscr'].get('dscr', 'N/A')} ({ratios['dscr'].get('risk_band', 'N/A')})
- LTV: {ratios['ltv'].get('ltv_percentage', 'N/A')} ({ratios['ltv'].get('risk_band', 'N/A')})
- Overall Risk: {ratios['overall_risk']}

Bank Statement Context:
{bank_context[:3000]}

Financial Statement Context:
{financial_context[:3000]}

Provide the following sections as a JSON object:
1. "applicant_summary" - Brief profile of the applicant based on documents
2. "income_assessment" - Assessment of income stability and adequacy
3. "recommendation" - Clear APPROVE / APPROVE WITH CONDITIONS / DECLINE recommendation with justification
4. "conditions" - List of conditions if recommending approval (as array of strings)
5. "analyst_notes" - Any additional observations or concerns

Base all assessments ONLY on the provided context. Flag where data is insufficient."""

        openai_client = self._auth.get_openai_client()

        try:
            response = openai_client.chat.completions.create(
                model=self._settings.azure_openai_deployment,
                messages=[
                    {"role": "system", "content": "You are a credit risk analyst generating CAM narratives. Output valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=2000,
            )
            import json
            content = response.choices[0].message.content
            # Try to parse JSON from response
            try:
                narrative = json.loads(content)
            except json.JSONDecodeError:
                # Attempt to extract JSON from markdown code block
                json_match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
                if json_match:
                    narrative = json.loads(json_match.group(1))
                else:
                    narrative = {
                        "applicant_summary": content,
                        "income_assessment": "",
                        "recommendation": "Manual review required — could not parse LLM output.",
                        "conditions": [],
                        "analyst_notes": "LLM output was not in expected JSON format.",
                    }
        except Exception as e:
            logger.error("Narrative generation failed: %s", str(e))
            narrative = {
                "applicant_summary": "Unable to generate — LLM service unavailable.",
                "income_assessment": "",
                "recommendation": "Manual review required.",
                "conditions": [],
                "analyst_notes": f"Generation error: {str(e)}",
            }

        return narrative

    def _analyse_bank_patterns(self, bank_results: list[dict]) -> dict:
        """Analyse bank statement search results for transaction patterns.

        Args:
            bank_results: Search results from bank statement documents.

        Returns:
            dict: Bank statement analysis with averages and flags.
        """
        # Default structure when data is insufficient
        analysis = {
            "average_monthly_inflow": 0.0,
            "average_monthly_outflow": 0.0,
            "average_closing_balance": 0.0,
            "salary_credits_detected": False,
            "irregular_transactions_flagged": [],
        }

        if not bank_results:
            return analysis

        all_text = " ".join([r["text"] for r in bank_results]).lower()

        # Detect salary credits
        salary_keywords = ["salary", "pay", "wages", "employment"]
        analysis["salary_credits_detected"] = any(
            kw in all_text for kw in salary_keywords
        )

        # Flag irregular patterns
        irregular_keywords = [
            "reversal", "returned", "bounced", "insufficient funds",
            "overdrawn", "penalty", "charge",
        ]
        for kw in irregular_keywords:
            if kw in all_text:
                analysis["irregular_transactions_flagged"].append(
                    f"'{kw}' detected in bank statement"
                )

        return analysis

    def _identify_data_gaps(
        self,
        extracted: dict,
        bank_results: list[dict],
        financial_results: list[dict],
    ) -> list[str]:
        """Identify missing or insufficient data for CAM preparation.

        Args:
            extracted: Extracted financial figures dictionary.
            bank_results: Bank statement search results.
            financial_results: Financial statement search results.

        Returns:
            list[str]: List of identified data gaps.
        """
        gaps = []

        if not bank_results:
            gaps.append("No bank statements found for this customer")
        if not financial_results:
            gaps.append("No financial statements found for this customer")
        if extracted["monthly_income"]["value"] is None:
            gaps.append("Monthly income could not be extracted from documents")
        if extracted["property_value"]["value"] is None:
            gaps.append("Property/collateral value not found in documents")
        if extracted["net_operating_income"]["value"] is None:
            gaps.append("Net operating income not identified in documents")

        return gaps

    def format_cam_as_docx(self, cam_dict: dict) -> bytes:
        """Generate a formatted Word document from CAM data.

        Creates a professional Word document with structured sections,
        tables for financial ratios, and formatted narrative content.

        Args:
            cam_dict: Complete CAM dictionary from generate_cam().

        Returns:
            bytes: Word document file bytes for download.
        """
        doc = DocxDocument()

        # Title
        title = doc.add_heading("Credit Appraisal Memorandum", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Reference and date
        doc.add_paragraph(
            f"Reference: {cam_dict['cam_reference']}\n"
            f"Generated: {cam_dict['generated_at']}\n"
            f"Branch: {cam_dict['branch_code']}\n"
            f"Customer: {cam_dict['customer_id']}"
        )

        # Loan Request
        doc.add_heading("1. Loan Request", level=1)
        loan = cam_dict["loan_request"]
        table = doc.add_table(rows=4, cols=2)
        table.style = "Table Grid"
        cells = [
            ("Purpose", loan["purpose"]),
            ("Amount", loan["amount_formatted"]),
            ("Tenure", f"{loan['tenure_months']} months ({loan['tenure_years']} years)"),
            ("Monthly Estimate", f"₦{loan['amount'] / max(loan['tenure_months'], 1):,.2f}"),
        ]
        for i, (label, value) in enumerate(cells):
            table.rows[i].cells[0].text = label
            table.rows[i].cells[1].text = str(value)

        # Applicant Summary
        doc.add_heading("2. Applicant Summary", level=1)
        doc.add_paragraph(cam_dict.get("applicant_summary", "N/A"))

        # Financial Analysis
        doc.add_heading("3. Financial Analysis", level=1)
        fa = cam_dict["financial_analysis"]
        doc.add_paragraph(fa.get("income_assessment", ""))

        doc.add_heading("Financial Ratios", level=2)
        ratio_table = doc.add_table(rows=4, cols=3)
        ratio_table.style = "Table Grid"
        ratio_table.rows[0].cells[0].text = "Ratio"
        ratio_table.rows[0].cells[1].text = "Value"
        ratio_table.rows[0].cells[2].text = "Risk Band"

        dti = fa.get("dti", {})
        ratio_table.rows[1].cells[0].text = "DTI"
        ratio_table.rows[1].cells[1].text = dti.get("dti_percentage", "N/A")
        ratio_table.rows[1].cells[2].text = dti.get("risk_band", "N/A")

        dscr = fa.get("dscr", {})
        ratio_table.rows[2].cells[0].text = "DSCR"
        ratio_table.rows[2].cells[1].text = str(dscr.get("dscr", "N/A"))
        ratio_table.rows[2].cells[2].text = dscr.get("risk_band", "N/A")

        ltv = fa.get("ltv", {})
        ratio_table.rows[3].cells[0].text = "LTV"
        ratio_table.rows[3].cells[1].text = ltv.get("ltv_percentage", "N/A")
        ratio_table.rows[3].cells[2].text = ltv.get("risk_band", "N/A")

        doc.add_paragraph(f"\nOverall Risk Assessment: {fa.get('overall_risk', 'N/A')}")

        # Bank Statement Analysis
        doc.add_heading("4. Bank Statement Analysis", level=1)
        bsa = cam_dict.get("bank_statement_analysis", {})
        doc.add_paragraph(
            f"Salary Credits Detected: {'Yes' if bsa.get('salary_credits_detected') else 'No'}"
        )
        if bsa.get("irregular_transactions_flagged"):
            doc.add_paragraph("Irregular Transactions Flagged:")
            for flag in bsa["irregular_transactions_flagged"]:
                doc.add_paragraph(f"  • {flag}")

        # Recommendation
        doc.add_heading("5. Recommendation", level=1)
        doc.add_paragraph(cam_dict.get("recommendation", "N/A"))

        # Conditions
        if cam_dict.get("conditions"):
            doc.add_heading("6. Conditions", level=1)
            for condition in cam_dict["conditions"]:
                doc.add_paragraph(f"• {condition}")

        # Data Gaps
        if cam_dict.get("data_gaps"):
            doc.add_heading("7. Data Gaps", level=1)
            for gap in cam_dict["data_gaps"]:
                doc.add_paragraph(f"⚠ {gap}")

        # Analyst Notes
        if cam_dict.get("analyst_notes"):
            doc.add_heading("8. Analyst Notes", level=1)
            doc.add_paragraph(cam_dict["analyst_notes"])

        # Save to bytes
        buffer = BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        return buffer.read()
