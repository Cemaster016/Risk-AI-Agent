"""Tests for the FinancialCalculator service.

Covers DTI, DSCR, and LTV calculations with known values,
risk band boundary testing, combined ratio calculations,
Nigerian currency format extraction, and edge cases.
"""

import pytest

from app.services.financial_calculator import FinancialCalculator


class TestDTICalculation:
    """Test cases for Debt-to-Income ratio calculations."""

    def test_dti_basic_calculation(self):
        """DTI with known values should return exact ratio."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=150000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        assert result["dti_ratio"] == 30.0
        assert result["dti_percentage"] == "30.00%"

    def test_dti_with_proposed_payment(self):
        """DTI including proposed payment adds to total debt."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=150000,
            gross_monthly_income=500000,
            include_proposed=True,
            proposed_monthly_payment=100000,
        )
        # (150000 + 100000) / 500000 * 100 = 50.0
        assert result["dti_ratio"] == 50.0

    def test_dti_conservative_band(self):
        """DTI below 36% should be Conservative."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=100000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        # 100000 / 500000 * 100 = 20.0%
        assert result["risk_band"] == "Conservative"

    def test_dti_moderate_band(self):
        """DTI between 36% and 43% should be Moderate."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=200000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        # 200000 / 500000 * 100 = 40.0%
        assert result["risk_band"] == "Moderate"

    def test_dti_elevated_band(self):
        """DTI between 43% and 50% should be Elevated."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=230000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        # 230000 / 500000 * 100 = 46.0%
        assert result["risk_band"] == "Elevated"

    def test_dti_high_band(self):
        """DTI above 50% should be High."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=300000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        # 300000 / 500000 * 100 = 60.0%
        assert result["risk_band"] == "High"

    def test_dti_zero_income(self):
        """DTI with zero income should return Cannot Calculate."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=150000,
            gross_monthly_income=0,
            include_proposed=False,
        )
        assert result["dti_ratio"] is None
        assert result["risk_band"] == "Cannot Calculate"

    def test_dti_boundary_at_36(self):
        """DTI exactly at 36% boundary is Moderate."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=360000,
            gross_monthly_income=1000000,
            include_proposed=False,
        )
        # 360000 / 1000000 * 100 = 36.0%
        assert result["risk_band"] == "Moderate"

    def test_dti_formula_breakdown_present(self):
        """DTI result should include formula breakdown string."""
        result = FinancialCalculator.calculate_dti(
            monthly_debt_payments=150000,
            gross_monthly_income=500000,
            include_proposed=False,
        )
        assert "formula_breakdown" in result
        assert "DTI =" in result["formula_breakdown"]


class TestDSCRCalculation:
    """Test cases for Debt Service Coverage Ratio calculations."""

    def test_dscr_basic_calculation(self):
        """DSCR with known values should return exact ratio."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=800000,
            total_debt_service=600000,
        )
        assert result["dscr"] == 1.33

    def test_dscr_strong_band(self):
        """DSCR above 1.5 should be Strong."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=1000000,
            total_debt_service=500000,
        )
        # 1000000 / 500000 = 2.0
        assert result["dscr"] == 2.0
        assert result["risk_band"] == "Strong"

    def test_dscr_adequate_band(self):
        """DSCR between 1.25 and 1.5 should be Adequate."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=700000,
            total_debt_service=500000,
        )
        # 700000 / 500000 = 1.4
        assert result["dscr"] == 1.4
        assert result["risk_band"] == "Adequate"

    def test_dscr_marginal_band(self):
        """DSCR between 1.0 and 1.25 should be Marginal."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=550000,
            total_debt_service=500000,
        )
        # 550000 / 500000 = 1.1
        assert result["dscr"] == 1.1
        assert result["risk_band"] == "Marginal"

    def test_dscr_insufficient_band(self):
        """DSCR below 1.0 should be Insufficient."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=400000,
            total_debt_service=500000,
        )
        # 400000 / 500000 = 0.8
        assert result["dscr"] == 0.8
        assert result["risk_band"] == "Insufficient"

    def test_dscr_zero_debt_service(self):
        """DSCR with zero debt service should return Cannot Calculate."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=800000,
            total_debt_service=0,
        )
        assert result["dscr"] is None
        assert result["risk_band"] == "Cannot Calculate"

    def test_dscr_formula_breakdown_present(self):
        """DSCR result should include formula breakdown string."""
        result = FinancialCalculator.calculate_dscr(
            net_operating_income=800000,
            total_debt_service=600000,
        )
        assert "DSCR =" in result["formula_breakdown"]


class TestLTVCalculation:
    """Test cases for Loan-to-Value ratio calculations."""

    def test_ltv_basic_calculation(self):
        """LTV with known values should return exact ratio."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=15000000,
            property_value=25000000,
        )
        assert result["ltv_ratio"] == 60.0
        assert result["ltv_percentage"] == "60.00%"

    def test_ltv_low_band(self):
        """LTV below 60% should be Low."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=10000000,
            property_value=25000000,
        )
        # 10M / 25M * 100 = 40%
        assert result["risk_band"] == "Low"

    def test_ltv_moderate_band(self):
        """LTV between 60% and 75% should be Moderate."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=17000000,
            property_value=25000000,
        )
        # 17M / 25M * 100 = 68%
        assert result["risk_band"] == "Moderate"

    def test_ltv_high_band(self):
        """LTV between 75% and 90% should be High."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=20000000,
            property_value=25000000,
        )
        # 20M / 25M * 100 = 80%
        assert result["risk_band"] == "High"

    def test_ltv_very_high_band(self):
        """LTV above 90% should be Very High."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=24000000,
            property_value=25000000,
        )
        # 24M / 25M * 100 = 96%
        assert result["risk_band"] == "Very High"

    def test_ltv_zero_property_value(self):
        """LTV with zero property value should return Cannot Calculate."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=15000000,
            property_value=0,
        )
        assert result["ltv_ratio"] is None
        assert result["risk_band"] == "Cannot Calculate"

    def test_ltv_formula_breakdown_present(self):
        """LTV result should include formula breakdown string."""
        result = FinancialCalculator.calculate_ltv(
            loan_amount=15000000,
            property_value=25000000,
        )
        assert "LTV =" in result["formula_breakdown"]


class TestCalculateAllRatios:
    """Test cases for combined ratio calculations."""

    def test_all_ratios_returns_all_components(self):
        """calculate_all_ratios should return dti, dscr, ltv, and overall."""
        result = FinancialCalculator.calculate_all_ratios(
            monthly_debt=150000,
            gross_income=500000,
            net_operating_income=800000,
            debt_service=600000,
            loan_amount=15000000,
            property_value=25000000,
        )
        assert "dti" in result
        assert "dscr" in result
        assert "ltv" in result
        assert "overall_risk" in result
        assert "summary" in result

    def test_all_ratios_low_risk(self):
        """Low values across all ratios should yield Low Risk."""
        result = FinancialCalculator.calculate_all_ratios(
            monthly_debt=100000,
            gross_income=500000,
            net_operating_income=1000000,
            debt_service=500000,
            loan_amount=10000000,
            property_value=25000000,
        )
        # DTI: 20% (Conservative), DSCR: 2.0 (Strong), LTV: 40% (Low)
        assert result["overall_risk"] == "Low Risk"

    def test_all_ratios_high_risk(self):
        """High values across ratios should yield High or Very High Risk."""
        result = FinancialCalculator.calculate_all_ratios(
            monthly_debt=300000,
            gross_income=500000,
            net_operating_income=400000,
            debt_service=500000,
            loan_amount=23000000,
            property_value=25000000,
        )
        # DTI: 60% (High), DSCR: 0.8 (Insufficient), LTV: 92% (Very High)
        assert result["overall_risk"] in ("High Risk", "Very High Risk")


class TestExtractFiguresFromText:
    """Test cases for Nigerian currency format extraction."""

    def test_extract_naira_symbol(self):
        """Should detect ₦ symbol with commas."""
        text = "Monthly income: ₦1,500,000. Monthly expenses: ₦800,000."
        result = FinancialCalculator.extract_figures_from_text(text)
        assert result["monthly_income"]["value"] == 1500000.0
        assert result["monthly_income"]["confidence"] > 0

    def test_extract_n_prefix(self):
        """Should detect N prefix format."""
        text = "Loan amount: N2,000,000. Property value: N5,000,000."
        result = FinancialCalculator.extract_figures_from_text(text)
        assert result["loan_amount"]["value"] == 2000000.0

    def test_extract_ngn_prefix(self):
        """Should detect NGN prefix format."""
        text = "Net operating income: NGN500000 per month."
        result = FinancialCalculator.extract_figures_from_text(text)
        assert result["net_operating_income"]["value"] == 500000.0

    def test_extract_no_match_returns_none(self):
        """Should return None values when no amounts found."""
        text = "This text has no financial figures."
        result = FinancialCalculator.extract_figures_from_text(text)
        assert result["monthly_income"]["value"] is None
        assert result["loan_amount"]["value"] is None

    def test_extract_with_decimal(self):
        """Should handle amounts with decimal places."""
        text = "Monthly income: ₦1,500,000.50"
        result = FinancialCalculator.extract_figures_from_text(text)
        assert result["monthly_income"]["value"] == 1500000.50
