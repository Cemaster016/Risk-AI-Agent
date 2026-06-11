"""Financial ratio calculator module.

Provides pure-Python calculations for key credit risk metrics:
DTI (Debt-to-Income), DSCR (Debt Service Coverage Ratio), and
LTV (Loan-to-Value). Each method includes the formula in its
docstring and returns structured results with risk band classification.
"""

import re
from typing import Optional


class FinancialCalculator:
    """Calculator for credit risk financial ratios.

    All methods are static and require no external dependencies.
    Returns structured dictionaries with ratio values, risk band
    classifications, interpretations, and formula breakdowns.
    """

    @staticmethod
    def calculate_dti(
        monthly_debt_payments: float,
        gross_monthly_income: float,
        include_proposed: bool = True,
        proposed_monthly_payment: float = 0.0,
    ) -> dict:
        """Calculate Debt-to-Income Ratio.

        Formula: (Total Monthly Debt Payments / Gross Monthly Income) × 100

        If include_proposed is True, the proposed loan payment is added
        to monthly debt obligations before calculating.

        Risk bands:
            - Conservative: < 36%
            - Moderate: 36% - 43%
            - Elevated: 43% - 50%
            - High: > 50%

        Args:
            monthly_debt_payments: Sum of all existing monthly debt obligations.
            gross_monthly_income: Total gross monthly income before deductions.
            include_proposed: Whether to include the proposed loan payment.
            proposed_monthly_payment: Monthly payment for the proposed facility.

        Returns:
            dict: Contains dti_ratio, dti_percentage, risk_band,
            interpretation, and formula_breakdown.

        Example:
            >>> FinancialCalculator.calculate_dti(150000, 500000)
            {'dti_ratio': 30.0, 'dti_percentage': '30.00%', ...}
        """
        if gross_monthly_income <= 0:
            return {
                "dti_ratio": None,
                "dti_percentage": "N/A",
                "risk_band": "Cannot Calculate",
                "interpretation": "Gross monthly income must be greater than zero.",
                "formula_breakdown": "Division by zero — income is 0 or negative.",
            }

        total_debt = monthly_debt_payments
        if include_proposed:
            total_debt += proposed_monthly_payment

        dti_ratio = (total_debt / gross_monthly_income) * 100

        # Determine risk band
        if dti_ratio < 36:
            risk_band = "Conservative"
            interpretation = (
                "DTI is within conservative limits. The borrower has "
                "comfortable debt servicing capacity."
            )
        elif dti_ratio < 43:
            risk_band = "Moderate"
            interpretation = (
                "DTI is moderate. The borrower can service debt but has "
                "limited buffer for additional obligations."
            )
        elif dti_ratio < 50:
            risk_band = "Elevated"
            interpretation = (
                "DTI is elevated. The borrower may face difficulty "
                "managing debt if income disruption occurs."
            )
        else:
            risk_band = "High"
            interpretation = (
                "DTI exceeds 50%. High risk of debt distress. "
                "Additional lending is not recommended without mitigants."
            )

        formula_breakdown = (
            f"DTI = (Total Monthly Debt / Gross Monthly Income) × 100\n"
            f"DTI = (₦{total_debt:,.2f} / ₦{gross_monthly_income:,.2f}) × 100\n"
            f"DTI = {dti_ratio:.2f}%"
        )

        return {
            "dti_ratio": round(dti_ratio, 2),
            "dti_percentage": f"{dti_ratio:.2f}%",
            "risk_band": risk_band,
            "interpretation": interpretation,
            "formula_breakdown": formula_breakdown,
        }

    @staticmethod
    def calculate_dscr(
        net_operating_income: float, total_debt_service: float
    ) -> dict:
        """Calculate Debt Service Coverage Ratio.

        Formula: Net Operating Income / Total Debt Service

        Risk bands:
            - Strong: > 1.5
            - Adequate: 1.25 - 1.5
            - Marginal: 1.0 - 1.25
            - Insufficient: < 1.0

        Args:
            net_operating_income: Net operating income available for
                debt service.
            total_debt_service: Total annual/periodic debt service
                obligations.

        Returns:
            dict: Contains dscr, risk_band, interpretation,
            and formula_breakdown.

        Example:
            >>> FinancialCalculator.calculate_dscr(800000, 600000)
            {'dscr': 1.33, 'risk_band': 'Adequate', ...}
        """
        if total_debt_service <= 0:
            return {
                "dscr": None,
                "risk_band": "Cannot Calculate",
                "interpretation": "Total debt service must be greater than zero.",
                "formula_breakdown": "Division by zero — debt service is 0 or negative.",
            }

        dscr = net_operating_income / total_debt_service

        if dscr > 1.5:
            risk_band = "Strong"
            interpretation = (
                "DSCR is strong. The business generates well above the "
                "income needed to service its debt obligations."
            )
        elif dscr >= 1.25:
            risk_band = "Adequate"
            interpretation = (
                "DSCR is adequate. The business can comfortably service "
                "debt but has moderate headroom."
            )
        elif dscr >= 1.0:
            risk_band = "Marginal"
            interpretation = (
                "DSCR is marginal. The business barely covers debt service. "
                "Any revenue decline could cause default."
            )
        else:
            risk_band = "Insufficient"
            interpretation = (
                "DSCR is below 1.0. The business cannot fully service "
                "its debt from operating income. High default risk."
            )

        formula_breakdown = (
            f"DSCR = Net Operating Income / Total Debt Service\n"
            f"DSCR = ₦{net_operating_income:,.2f} / ₦{total_debt_service:,.2f}\n"
            f"DSCR = {dscr:.2f}"
        )

        return {
            "dscr": round(dscr, 2),
            "risk_band": risk_band,
            "interpretation": interpretation,
            "formula_breakdown": formula_breakdown,
        }

    @staticmethod
    def calculate_ltv(loan_amount: float, property_value: float) -> dict:
        """Calculate Loan-to-Value Ratio.

        Formula: (Loan Amount / Property Value) × 100

        Risk bands:
            - Low: < 60%
            - Moderate: 60% - 75%
            - High: 75% - 90%
            - Very High: > 90%

        Args:
            loan_amount: Requested or outstanding loan amount.
            property_value: Appraised value of the collateral property.

        Returns:
            dict: Contains ltv_ratio, ltv_percentage, risk_band,
            interpretation, and formula_breakdown.

        Example:
            >>> FinancialCalculator.calculate_ltv(15000000, 25000000)
            {'ltv_ratio': 60.0, 'ltv_percentage': '60.00%', ...}
        """
        if property_value <= 0:
            return {
                "ltv_ratio": None,
                "ltv_percentage": "N/A",
                "risk_band": "Cannot Calculate",
                "interpretation": "Property value must be greater than zero.",
                "formula_breakdown": "Division by zero — property value is 0 or negative.",
            }

        ltv_ratio = (loan_amount / property_value) * 100

        if ltv_ratio < 60:
            risk_band = "Low"
            interpretation = (
                "LTV is low. Strong collateral coverage — the property "
                "value significantly exceeds the loan amount."
            )
        elif ltv_ratio < 75:
            risk_band = "Moderate"
            interpretation = (
                "LTV is moderate. Adequate collateral coverage with "
                "reasonable equity buffer."
            )
        elif ltv_ratio < 90:
            risk_band = "High"
            interpretation = (
                "LTV is high. Limited equity buffer — a decline in "
                "property value could result in negative equity."
            )
        else:
            risk_band = "Very High"
            interpretation = (
                "LTV exceeds 90%. Very thin equity buffer. "
                "High exposure in event of property value decline."
            )

        formula_breakdown = (
            f"LTV = (Loan Amount / Property Value) × 100\n"
            f"LTV = (₦{loan_amount:,.2f} / ₦{property_value:,.2f}) × 100\n"
            f"LTV = {ltv_ratio:.2f}%"
        )

        return {
            "ltv_ratio": round(ltv_ratio, 2),
            "ltv_percentage": f"{ltv_ratio:.2f}%",
            "risk_band": risk_band,
            "interpretation": interpretation,
            "formula_breakdown": formula_breakdown,
        }

    @staticmethod
    def calculate_all_ratios(
        monthly_debt: float,
        gross_income: float,
        net_operating_income: float,
        debt_service: float,
        loan_amount: float,
        property_value: float,
        proposed_monthly_payment: float = 0.0,
    ) -> dict:
        """Calculate all three financial ratios and provide combined risk assessment.

        Computes DTI, DSCR, and LTV, then derives an overall risk
        classification based on the combination of individual results.

        Args:
            monthly_debt: Total existing monthly debt payments.
            gross_income: Gross monthly income.
            net_operating_income: Net operating income for DSCR.
            debt_service: Total debt service for DSCR.
            loan_amount: Loan amount for LTV.
            property_value: Property value for LTV.
            proposed_monthly_payment: Proposed new monthly payment.

        Returns:
            dict: Contains dti, dscr, ltv sub-dicts and overall_risk
            assessment with summary.
        """
        dti = FinancialCalculator.calculate_dti(
            monthly_debt, gross_income, True, proposed_monthly_payment
        )
        dscr = FinancialCalculator.calculate_dscr(
            net_operating_income, debt_service
        )
        ltv = FinancialCalculator.calculate_ltv(loan_amount, property_value)

        # Determine overall risk
        risk_scores = {"Conservative": 1, "Low": 1, "Strong": 1,
                       "Moderate": 2, "Adequate": 2,
                       "Elevated": 3, "High": 3, "Marginal": 3,
                       "Very High": 4, "Insufficient": 4,
                       "Cannot Calculate": 0}

        bands = [dti.get("risk_band", ""), dscr.get("risk_band", ""),
                 ltv.get("risk_band", "")]
        scores = [risk_scores.get(b, 0) for b in bands]
        valid_scores = [s for s in scores if s > 0]

        if not valid_scores:
            overall_risk = "Insufficient Data"
            summary = "Unable to determine overall risk — insufficient data for calculations."
        else:
            avg_score = sum(valid_scores) / len(valid_scores)
            if avg_score <= 1.5:
                overall_risk = "Low Risk"
                summary = "All key ratios are within acceptable limits. Lending is supportable."
            elif avg_score <= 2.5:
                overall_risk = "Moderate Risk"
                summary = "Ratios indicate moderate risk. Lending may proceed with conditions."
            elif avg_score <= 3.5:
                overall_risk = "High Risk"
                summary = "One or more ratios indicate elevated risk. Enhanced due diligence required."
            else:
                overall_risk = "Very High Risk"
                summary = "Multiple ratios indicate severe risk. Lending is not recommended."

        return {
            "dti": dti,
            "dscr": dscr,
            "ltv": ltv,
            "overall_risk": overall_risk,
            "summary": summary,
        }

    @staticmethod
    def extract_figures_from_text(text: str) -> dict:
        """Parse financial text to extract numeric values.

        Detects Nigerian currency formats including:
        - ₦1,500,000
        - N2,000,000
        - NGN500000
        - 1,500,000.00

        Looks for contextual keywords to map values to financial fields.

        Args:
            text: Financial text to parse for numeric values.

        Returns:
            dict: Extracted values with confidence scores, containing:
                - monthly_income: dict with 'value' and 'confidence'
                - monthly_expenses: dict with 'value' and 'confidence'
                - loan_amount: dict with 'value' and 'confidence'
                - property_value: dict with 'value' and 'confidence'
                - net_operating_income: dict with 'value' and 'confidence'
                - debt_service: dict with 'value' and 'confidence'

        Example:
            >>> text = "Monthly income: ₦1,500,000. Loan request: ₦15,000,000"
            >>> FinancialCalculator.extract_figures_from_text(text)
            {'monthly_income': {'value': 1500000.0, 'confidence': 0.8}, ...}
        """
        # Currency pattern: matches ₦, N, NGN prefix with digits and commas
        currency_pattern = r"[₦N](?:GN)?\s*([\d,]+(?:\.\d{2})?)"

        results = {
            "monthly_income": {"value": None, "confidence": 0.0},
            "monthly_expenses": {"value": None, "confidence": 0.0},
            "loan_amount": {"value": None, "confidence": 0.0},
            "property_value": {"value": None, "confidence": 0.0},
            "net_operating_income": {"value": None, "confidence": 0.0},
            "debt_service": {"value": None, "confidence": 0.0},
        }

        # Define keyword mappings for contextual extraction
        field_keywords = {
            "monthly_income": [
                r"monthly\s+income", r"gross\s+income", r"salary",
                r"monthly\s+earnings", r"take\s+home",
            ],
            "monthly_expenses": [
                r"monthly\s+expense", r"total\s+expense",
                r"monthly\s+obligation", r"outflow",
            ],
            "loan_amount": [
                r"loan\s+amount", r"facility\s+amount", r"loan\s+request",
                r"credit\s+facility", r"requested\s+amount",
            ],
            "property_value": [
                r"property\s+value", r"collateral\s+value",
                r"market\s+value", r"appraised\s+value",
            ],
            "net_operating_income": [
                r"net\s+operating\s+income", r"NOI",
                r"operating\s+profit", r"net\s+income",
            ],
            "debt_service": [
                r"debt\s+service", r"total\s+debt",
                r"annual\s+debt", r"debt\s+obligation",
            ],
        }

        text_lower = text.lower()

        for field, keywords in field_keywords.items():
            for keyword in keywords:
                # Look for keyword followed by currency amount
                pattern = (
                    keyword + r"[:\s]*" + currency_pattern
                )
                match = re.search(pattern, text_lower)
                if match:
                    value_str = match.group(1).replace(",", "")
                    try:
                        value = float(value_str)
                        results[field] = {
                            "value": value,
                            "confidence": 0.8,
                        }
                        break
                    except ValueError:
                        continue

            # If not found via keyword, try standalone currency amounts
            if results[field]["value"] is None:
                amounts = re.findall(currency_pattern, text)
                if amounts:
                    # Assign based on magnitude heuristics
                    parsed = []
                    for amt in amounts:
                        try:
                            parsed.append(float(amt.replace(",", "")))
                        except ValueError:
                            continue
                    if parsed and results[field]["value"] is None:
                        results[field] = {
                            "value": None,
                            "confidence": 0.0,
                        }

        return results
