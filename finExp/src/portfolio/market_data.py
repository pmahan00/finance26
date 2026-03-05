"""
Market data fetcher using Yahoo Finance.
Provides current price, TTM dividend per share, TTM yield, and payment frequency.
"""

import pandas as pd
import yfinance as yf
from src.utils.logger import setup_logger

logger = setup_logger("MarketData")

_EMPTY_PROFILE = {
    "price": 0.0,
    "ttm_div_ps": 0.0,
    "ttm_yield": 0.0,
    "frequency": "None",
}


def fetch_asset_data(ticker: str) -> dict:
    """
    Fetch current price and basic dividend yield from yfinance .info.
    Prefer fetch_dividend_profile() for TTM-based values and frequency.
    """
    if pd.isna(ticker):
        return {"price": 0.0, "dividend_yield": 0.0}

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        price = info.get("currentPrice", info.get("regularMarketPreviousClose", 0.0)) or 0.0
        div_yield = info.get("dividendYield", info.get("trailingAnnualDividendYield", 0.0))
        return {"price": float(price), "dividend_yield": float(div_yield or 0.0)}
    except Exception as e:
        logger.error(f"Error fetching data for {ticker}: {e}")
        return {"price": 0.0, "dividend_yield": 0.0}


def _infer_frequency(dividends: pd.Series, lookback_years: int = 2) -> str:
    """
    Infer dividend payment frequency from historical payments.

    Counts months with a dividend > 0 over the lookback period:
      ≥10 → Monthly, ≥3 → Quarterly, ≥2 → Semi-Annual, ≥1 → Annual, else None
    """
    if dividends.empty:
        return "None"

    today = (
        pd.Timestamp.today(tz=dividends.index.tz)
        if hasattr(dividends.index, "tz") and dividends.index.tz
        else pd.Timestamp.today()
    )
    cutoff = today - pd.DateOffset(years=lookback_years)
    recent = dividends[dividends.index >= cutoff]

    if recent.empty:
        return "None"

    monthly_sums = recent.sort_index().resample("ME").sum()
    pay_months = int((monthly_sums > 0).sum())

    if pay_months >= 10:
        return "Monthly"
    if pay_months >= 3:
        return "Quarterly"
    if pay_months >= 2:
        return "Semi-Annual"
    if pay_months >= 1:
        return "Annual"
    return "None"


def fetch_dividend_profile(ticker: str) -> dict:
    """
    Return price, TTM dividend per share, TTM yield, and inferred payment frequency.

    Returns dict with keys: price, ttm_div_ps, ttm_yield, frequency
    """
    if pd.isna(ticker):
        return dict(_EMPTY_PROFILE)

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        price = info.get("currentPrice", info.get("regularMarketPreviousClose", 0.0)) or 0.0

        dividends = t.dividends
        if dividends is None or dividends.empty:
            return {"price": float(price), "ttm_div_ps": 0.0, "ttm_yield": 0.0, "frequency": "None"}

        # TTM dividend per share
        today = (
            pd.Timestamp.today(tz=dividends.index.tz)
            if hasattr(dividends.index, "tz") and dividends.index.tz
            else pd.Timestamp.today()
        )
        one_year_ago = today - pd.DateOffset(years=1)
        ttm_div_ps = float(dividends[dividends.index >= one_year_ago].sum())

        frequency = _infer_frequency(dividends)
        ttm_yield = (ttm_div_ps / price) if price > 0 else 0.0

        logger.debug(f"{ticker}: price={price:.2f}, ttm_div={ttm_div_ps:.4f}, freq={frequency}")

        return {
            "price": float(price),
            "ttm_div_ps": ttm_div_ps,
            "ttm_yield": ttm_yield,
            "frequency": frequency,
        }
    except Exception as e:
        logger.error(f"Error fetching dividend profile for {ticker}: {e}")
        return dict(_EMPTY_PROFILE)


def enrich_portfolio_with_market_data(df: pd.DataFrame, skip_market: bool = False) -> pd.DataFrame:
    """
    Add market data columns to the portfolio DataFrame.

    If skip_market is True, fills columns with zeros (offline mode).
    Columns added: Current_Price, TTM_Dividend_ps, dividend_yield, Dividend_Frequency
    """
    if skip_market:
        logger.info("Skipping market data fetch (offline mode)")
        df["Current_Price"] = 0.0
        df["TTM_Dividend_ps"] = 0.0
        df["dividend_yield"] = 0.0
        df["Dividend_Frequency"] = "None"
        return df

    logger.info("Fetching market & dividend profiles from Yahoo Finance...")
    profiles = [fetch_dividend_profile(t) for t in df["Ticker"]]

    df["Current_Price"] = [p["price"] for p in profiles]
    df["TTM_Dividend_ps"] = [p["ttm_div_ps"] for p in profiles]
    df["dividend_yield"] = [p["ttm_yield"] for p in profiles]
    df["Dividend_Frequency"] = [p["frequency"] for p in profiles]

    return df