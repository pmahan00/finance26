"""
Data models for financial enrichment results.
These define the expected JSON structures returned by the Gemini extraction.
"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import json


@dataclass
class AnalystRatings:
    """Analyst ratings synthesis from Perplexity Finance /analysis."""
    consensus: str = ""                    # e.g. "Buy", "Hold", "Sell"
    buy_count: int = 0
    hold_count: int = 0
    sell_count: int = 0
    average_price_target: float = 0.0
    high_price_target: float = 0.0
    low_price_target: float = 0.0
    current_price: float = 0.0
    upside_pct: float = 0.0
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EarningsData:
    """Earnings information from Perplexity Finance /earnings."""
    last_earnings_date: str = ""
    last_eps_actual: float = 0.0
    last_eps_estimate: float = 0.0
    last_eps_surprise_pct: float = 0.0
    next_earnings_date: str = ""
    next_eps_estimate: float = 0.0
    last_revenue_actual: str = ""
    last_revenue_estimate: str = ""
    earnings_history: list = field(default_factory=list)  # list of dicts
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PredictionData:
    """Prediction/forecast data from Perplexity Finance /predictions."""
    short_term_outlook: str = ""           # e.g. "Bullish", "Bearish", "Neutral"
    one_month_prediction: str = ""
    three_month_prediction: str = ""
    one_year_prediction: str = ""
    ai_confidence: str = ""
    key_factors: list = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class HistoricalData:
    """Weekly historical data from Perplexity Finance /historical-data."""
    period: str = "1week"
    data_points: list = field(default_factory=list)  # list of {date, open, high, low, close, volume}
    fifty_two_week_high: float = 0.0
    fifty_two_week_low: float = 0.0
    ytd_return_pct: float = 0.0
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EnrichmentResult:
    """Combined enrichment result for a single ticker."""
    ticker: str = ""
    asset_name: str = ""
    enrichment_timestamp: str = ""
    analyst_ratings: Optional[AnalystRatings] = None
    earnings: Optional[EarningsData] = None
    predictions: Optional[PredictionData] = None
    historical: Optional[HistoricalData] = None
    errors: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {
            "ticker": self.ticker,
            "asset_name": self.asset_name,
            "enrichment_timestamp": self.enrichment_timestamp,
            "errors": self.errors,
        }
        if self.analyst_ratings:
            d["analyst_ratings"] = self.analyst_ratings.to_dict()
        if self.earnings:
            d["earnings"] = self.earnings.to_dict()
        if self.predictions:
            d["predictions"] = self.predictions.to_dict()
        if self.historical:
            d["historical"] = self.historical.to_dict()
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)