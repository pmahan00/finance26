"""
Dividend calculations: portfolio metrics, savings goals, and quarterly estimates.

Key concepts:
- Contributions-based approach: uses monthly savings amounts × dividend yield
  to approximate expected dividends (since we don't know exact share counts).
- Holdings-based approach: if Shares and TTM_Dividend_ps columns exist,
  uses actual share counts for more accurate estimates.
"""

import pandas as pd
from src.utils.logger import setup_logger

logger = setup_logger("DividendCalc")


def _ensure_numeric(df: pd.DataFrame, cols: list[str]) -> None:
    """Coerce columns to numeric, filling NaN with 0.0 in-place."""
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        else:
            df[col] = 0.0


def calculate_portfolio_metrics(df: pd.DataFrame) -> tuple[float, float]:
    """
    Calculate contribution-weighted average dividend yield and projected annual dividend.

    Uses monthly contribution amounts and current TTM yield to approximate
    expected dividends from this year's contributions.

    Args:
        df: Portfolio DataFrame with columns 'Amount (€)' and 'dividend_yield'

    Returns:
        (average_yield, total_annual_dividend) — yield as a decimal (e.g. 0.015)
    """
    if df is None or df.empty:
        return 0.0, 0.0

    _ensure_numeric(df, ["Amount (€)", "dividend_yield"])

    df["Annual_Investment"] = df["Amount (€)"] * 12.0
    df["Expected_Annual_Dividend"] = df["Annual_Investment"] * df["dividend_yield"]

    total_annual_dividend = df["Expected_Annual_Dividend"].sum()
    total_annual_investment = df["Annual_Investment"].sum()

    avg_yield = total_annual_dividend / total_annual_investment if total_annual_investment > 0 else 0.0

    logger.info(
        f"Portfolio yield: {avg_yield*100:.2f}%, "
        f"Projected annual dividend: €{total_annual_dividend:.2f}"
    )

    return avg_yield, float(total_annual_dividend)


def calculate_savings_goal_months(
    target_monthly_dividend: float,
    avg_yield: float,
    months_to_goal: int,
    expected_annual_return: float = 0.0,
) -> dict:
    """
    Compute required capital and monthly savings to reach a target monthly dividend.

    The calculation:
    1. required_capital = (target_monthly_dividend × 12) / avg_yield
    2. If expected_annual_return > 0, uses future-value-of-annuity formula
       to account for compounding during the saving period.
    3. Otherwise, simple division: required_capital / months_to_goal.

    Args:
        target_monthly_dividend: Desired monthly dividend income in EUR
        avg_yield: Portfolio average dividend yield as decimal (e.g. 0.015 for 1.5%)
        months_to_goal: Number of months to accumulate the capital
        expected_annual_return: Expected annual capital appreciation (0.05 = 5%)

    Returns:
        Dict with keys: target_monthly_dividend, required_total_capital,
        required_monthly_savings, months_to_goal, assumed_monthly_return.
        May include 'error' key if inputs are invalid.
    """
    monthly_return = (expected_annual_return or 0.0) / 12.0

    result = {
        "target_monthly_dividend": float(target_monthly_dividend),
        "required_total_capital": None,
        "required_monthly_savings": None,
        "months_to_goal": int(months_to_goal),
        "assumed_monthly_return": monthly_return,
    }

    if avg_yield is None or avg_yield <= 0:
        result["error"] = "Portfolio yield is 0 or unavailable. Cannot calculate dividend goals."
        logger.warning(result["error"])
        return result

    if months_to_goal is None or int(months_to_goal) <= 0:
        result["error"] = "months_to_goal must be a positive integer."
        logger.warning(result["error"])
        return result

    target_annual_dividend = target_monthly_dividend * 12.0
    required_capital = target_annual_dividend / avg_yield
    result["required_total_capital"] = float(required_capital)

    n = int(months_to_goal)
    if monthly_return > 0:
        # Future Value of annuity: FV = PMT × [((1+r)^n - 1) / r]
        # Solving for PMT: PMT = FV / [((1+r)^n - 1) / r]
        annuity_factor = ((1 + monthly_return) ** n - 1) / monthly_return
        required_monthly_savings = required_capital / annuity_factor
    else:
        required_monthly_savings = required_capital / n

    result["required_monthly_savings"] = float(required_monthly_savings)

    logger.info(
        f"Goal €{target_monthly_dividend}/mo in {n} months: "
        f"need €{required_capital:,.0f} capital, "
        f"save €{required_monthly_savings:,.0f}/mo"
    )

    return result


def estimate_next_quarter_dividends(df: pd.DataFrame) -> float:
    """
    Estimate next-quarter dividends for the portfolio.

    Strategy:
    1. If 'Shares' and 'TTM_Dividend_ps' columns exist → holdings-based:
       next_quarter ≈ (TTM_Dividend_ps / 4) × Shares
    2. Otherwise → contributions-based:
       next_quarter ≈ Expected_Annual_Dividend × 0.25
       (only for assets with a dividend frequency, not accumulating funds)

    Returns:
        Estimated next-quarter dividend in EUR
    """
    if df is None or df.empty:
        return 0.0

    # Strategy 1: Holdings-based
    if "Shares" in df.columns and "TTM_Dividend_ps" in df.columns:
        _ensure_numeric(df, ["Shares", "TTM_Dividend_ps"])
        estimate = ((df["TTM_Dividend_ps"] / 4.0) * df["Shares"]).sum()
        logger.info(f"Next-quarter estimate (holdings-based): €{estimate:.2f}")
        return float(estimate)

    # Strategy 2: Contributions-based fallback
    if "Expected_Annual_Dividend" not in df.columns:
        _ensure_numeric(df, ["Amount (€)", "dividend_yield"])
        df["Annual_Investment"] = df["Amount (€)"] * 12.0
        df["Expected_Annual_Dividend"] = df["Annual_Investment"] * df["dividend_yield"]

    freq_col = df.get("Dividend_Frequency")
    distributing_freqs = {"Monthly", "Quarterly", "Semi-Annual", "Annual"}

    if freq_col is not None:
        quarter_fraction = freq_col.fillna("None").apply(
            lambda f: 0.25 if f in distributing_freqs else 0.0
        )
    else:
        quarter_fraction = pd.Series(0.25, index=df.index)

    estimate = (df["Expected_Annual_Dividend"] * quarter_fraction).sum()
    logger.info(f"Next-quarter estimate (contributions-based): €{estimate:.2f}")
    return float(estimate)