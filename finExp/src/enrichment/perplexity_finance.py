"""
Perplexity Finance data enrichment via Gemini URL parsing.

Uses the same pattern as data_congress.py — sends Perplexity Finance URLs
to Gemini with enterprise_web_search tool to extract structured financial data.

Supported endpoints:
  - /analysis       → Analyst ratings, consensus, price targets
  - /historical-data → Weekly historical price data
  - /earnings       → Earnings reports and estimates
  - /predictions    → AI predictions and forecasts
"""

import os
import re
import json
import time
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

from config.settings import DATA_OUTPUT_DIR
from config.enrichment_settings import (
    PERPLEXITY_FINANCE_URLS,
    DEFAULT_ENRICHMENT_SECTIONS,
    ENRICHMENT_CACHE_TTL_HOURS,
    ENRICHMENT_POLITE_SLEEP,
)
from src.enrichment.models import (
    AnalystRatings,
    EarningsData,
    PredictionData,
    HistoricalData,
    EnrichmentResult,
)
from src.utils.logger import setup_logger

logger = setup_logger("PerplexityFinance")

DB_PATH = str(DATA_OUTPUT_DIR / "enrichment.db")


# ── Database Setup ───────────────────────────────────────────────────────

def _setup_enrichment_db():
    """Create enrichment cache tables if they don't exist."""
    os.makedirs(DATA_OUTPUT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS enrichment_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            section TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            raw_response TEXT,
            parsed_json TEXT,
            model_used TEXT,
            UNIQUE(ticker, section)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS enrichment_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL UNIQUE,
            asset_name TEXT,
            last_enriched TEXT NOT NULL,
            full_result_json TEXT,
            errors TEXT
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_enrichment_ticker
        ON enrichment_cache(ticker)
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_enrichment_fetched
        ON enrichment_cache(fetched_at)
    """)
    conn.commit()
    conn.close()
    logger.debug(f"Enrichment DB ready at: {DB_PATH}")


def _is_cache_fresh(ticker: str, section: str) -> Optional[dict]:
    """
    Check if we have a recent cached result for this ticker+section.
    Returns parsed JSON dict if cache is fresh, None otherwise.
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT fetched_at, parsed_json FROM enrichment_cache WHERE ticker = ? AND section = ?",
        (ticker, section)
    )
    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    fetched_at = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
    if datetime.now() - fetched_at < timedelta(hours=ENRICHMENT_CACHE_TTL_HOURS):
        try:
            return json.loads(row[1]) if row[1] else None
        except json.JSONDecodeError:
            return None

    return None


def _save_to_cache(ticker: str, section: str, raw_response: str, parsed_json: dict, model: str):
    """Save enrichment result to cache DB."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        INSERT OR REPLACE INTO enrichment_cache (ticker, section, fetched_at, raw_response, parsed_json, model_used)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (ticker, section, now, raw_response, json.dumps(parsed_json, ensure_ascii=False), model))
    conn.commit()
    conn.close()


def _save_enrichment_summary(result: EnrichmentResult):
    """Save the full enrichment result summary."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        INSERT OR REPLACE INTO enrichment_summary (ticker, asset_name, last_enriched, full_result_json, errors)
        VALUES (?, ?, ?, ?, ?)
    """, (
        result.ticker,
        result.asset_name,
        now,
        result.to_json(),
        json.dumps(result.errors, ensure_ascii=False),
    ))
    conn.commit()
    conn.close()


# ── Gemini Client Initialization ─────────────────────────────────────────

# src/enrichment/perplexity_finance.py

# ... existing imports ...

def _init_gemini_client():
    """Initialize the Gemini client with enterprise web search tool."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
        from google import genai
        from google.genai import types
        from google.genai.types import HttpOptions
    except ImportError as e:
        logger.error(f"Missing AI dependencies: {e}")
        return None, None, None, None

    base_url = os.getenv("NEXUS_BASE_URL")
    api_key = os.getenv("NEXUS_API_KEY")
    model_id = os.getenv("TEXT_MODEL", "gemini-3-pro-preview")

    if not api_key:
        logger.error("NEXUS_API_KEY not set in environment.")
        return None, None, None, None

    # --- FIX STARTS HERE ---
    client = genai.Client(
        http_options=HttpOptions(base_url=base_url) if base_url else None,
        api_key=api_key,
        vertexai=True  # <--- ADD THIS LINE to enable EnterpriseWebSearch
    )
    # --- FIX ENDS HERE ---

    return client, model_id, types, genai

# ... rest of the file remains unchanged ...


# ── Extraction Prompts ───────────────────────────────────────────────────

def _build_analysis_prompt(url: str, ticker: str) -> str:
    return f"""
You are an expert financial data extractor.
Visit and read the following URL: {url}

Extract the analyst ratings and price target information for ticker {ticker}.
Respond ONLY with a valid JSON object (no markdown, no explanation):
{{
    "consensus": "Buy/Hold/Sell/Strong Buy/Strong Sell",
    "buy_count": <number of buy ratings>,
    "hold_count": <number of hold ratings>,
    "sell_count": <number of sell ratings>,
    "average_price_target": <average target price as float>,
    "high_price_target": <highest target price as float>,
    "low_price_target": <lowest target price as float>,
    "current_price": <current stock price as float>,
    "upside_pct": <upside percentage from current to average target>,
    "summary": "Brief 2-3 sentence summary of analyst sentiment"
}}
If data is not available for a field, use 0 or empty string.
"""


def _build_earnings_prompt(url: str, ticker: str) -> str:
    return f"""
You are an expert financial data extractor.
Visit and read the following URL: {url}

Extract the earnings information for ticker {ticker}.
Respond ONLY with a valid JSON object (no markdown, no explanation):
{{
    "last_earnings_date": "YYYY-MM-DD or empty",
    "last_eps_actual": <actual EPS as float>,
    "last_eps_estimate": <estimated EPS as float>,
    "last_eps_surprise_pct": <surprise percentage as float>,
    "next_earnings_date": "YYYY-MM-DD or empty",
    "next_eps_estimate": <next quarter EPS estimate as float>,
    "last_revenue_actual": "revenue string e.g. $10.5B",
    "last_revenue_estimate": "estimated revenue string",
    "earnings_history": [
        {{
            "date": "YYYY-MM-DD",
            "eps_actual": <float>,
            "eps_estimate": <float>,
            "surprise_pct": <float>
        }}
    ],
    "summary": "Brief 2-3 sentence summary of earnings performance"
}}
If data is not available for a field, use 0 or empty string.
"""


def _build_predictions_prompt(url: str, ticker: str) -> str:
    return f"""
You are an expert financial data extractor.
Visit and read the following URL: {url}

Extract the prediction/forecast information for ticker {ticker}.
Respond ONLY with a valid JSON object (no markdown, no explanation):
{{
    "short_term_outlook": "Bullish/Bearish/Neutral",
    "one_month_prediction": "Brief prediction for 1 month",
    "three_month_prediction": "Brief prediction for 3 months",
    "one_year_prediction": "Brief prediction for 1 year",
    "ai_confidence": "High/Medium/Low",
    "key_factors": ["factor1", "factor2", "factor3"],
    "summary": "Brief 2-3 sentence summary of predictions"
}}
If data is not available for a field, use empty string or empty list.
"""


def _build_historical_prompt(url: str, ticker: str) -> str:
    return f"""
You are an expert financial data extractor.
Visit and read the following URL: {url}

Extract the weekly historical price data for ticker {ticker}.
Respond ONLY with a valid JSON object (no markdown, no explanation):
{{
    "period": "1week",
    "data_points": [
        {{
            "date": "YYYY-MM-DD",
            "open": <float>,
            "high": <float>,
            "low": <float>,
            "close": <float>,
            "volume": <integer>
        }}
    ],
    "fifty_two_week_high": <float>,
    "fifty_two_week_low": <float>,
    "ytd_return_pct": <float>,
    "summary": "Brief summary of recent price action"
}}
Include the most recent 10-12 weekly data points. If data is not available, use 0.
"""


SECTION_PROMPT_BUILDERS = {
    "analysis": _build_analysis_prompt,
    "earnings": _build_earnings_prompt,
    "predictions": _build_predictions_prompt,
    "historical_data": _build_historical_prompt,
}

SECTION_MODEL_MAP = {
    "analysis": AnalystRatings,
    "earnings": EarningsData,
    "predictions": PredictionData,
    "historical_data": HistoricalData,
}


# ── Core Fetch Logic ─────────────────────────────────────────────────────

def _fetch_section(
    client, model_id, types,
    ticker: str, section: str, use_cache: bool = True
) -> tuple[Optional[dict], Optional[str]]:
    """
    Fetch a single section of Perplexity Finance data for a ticker.

    Returns:
        (parsed_dict, error_string) — one of them will be None
    """
    # Check cache first
    if use_cache:
        cached = _is_cache_fresh(ticker, section)
        if cached:
            logger.info(f"[CACHE HIT] {ticker}/{section}")
            return cached, None

    # Build URL and prompt
    url_template = PERPLEXITY_FINANCE_URLS.get(section)
    if not url_template:
        return None, f"Unknown section: {section}"

    url = url_template.format(ticker=ticker)
    prompt_builder = SECTION_PROMPT_BUILDERS.get(section)
    if not prompt_builder:
        return None, f"No prompt builder for section: {section}"

    prompt = prompt_builder(url, ticker)

    logger.info(f"[FETCH] {ticker}/{section} from {url}")

    try:
        config = types.GenerateContentConfig(
            temperature=0.1,
            tools=[types.Tool(enterprise_web_search=types.EnterpriseWebSearch())]
        )
        resp = client.models.generate_content(
            model=model_id,
            contents=[prompt],
            config=config,
        )
        raw = resp.text or ""
        logger.debug(f"[RESPONSE] {ticker}/{section} length={len(raw)}")

        # Extract JSON from response
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            return None, f"No JSON found in response for {ticker}/{section}"

        parsed = json.loads(m.group(0))

        # Cache the result
        _save_to_cache(ticker, section, raw, parsed, model_id)

        return parsed, None

    except json.JSONDecodeError as e:
        err = f"Invalid JSON for {ticker}/{section}: {e}"
        logger.error(err)
        return None, err
    except Exception as e:
        err = f"Fetch failed for {ticker}/{section}: {e}"
        logger.error(err)
        return None, err


def _dict_to_dataclass(section: str, data: dict):
    """Convert a parsed dict to the appropriate dataclass."""
    cls = SECTION_MODEL_MAP.get(section)
    if not cls:
        return None
    # Only pass keys that the dataclass expects
    valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
    filtered = {k: v for k, v in data.items() if k in valid_keys}
    return cls(**filtered)


# ── Public API ───────────────────────────────────────────────────────────

def enrich_ticker(
    ticker: str,
    asset_name: str = "",
    sections: Optional[list[str]] = None,
    use_cache: bool = True,
) -> EnrichmentResult:
    """
    Enrich a single ticker with data from Perplexity Finance.

    Args:
        ticker: Yahoo Finance ticker symbol (e.g. "NVDA", "ALV.DE")
        asset_name: Human-readable name for display
        sections: List of sections to fetch. Defaults to DEFAULT_ENRICHMENT_SECTIONS.
        use_cache: Whether to use cached results if fresh enough.

    Returns:
        EnrichmentResult with all fetched data
    """
    _setup_enrichment_db()

    sections = sections or DEFAULT_ENRICHMENT_SECTIONS

    client, model_id, types_mod, _ = _init_gemini_client()
    if not client:
        return EnrichmentResult(
            ticker=ticker,
            asset_name=asset_name,
            enrichment_timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            errors=["Failed to initialize Gemini client"],
        )

    result = EnrichmentResult(
        ticker=ticker,
        asset_name=asset_name,
        enrichment_timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )

    for section in sections:
        parsed, error = _fetch_section(client, model_id, types_mod, ticker, section, use_cache)

        if error:
            result.errors.append(error)
            logger.warning(f"[SKIP] {ticker}/{section}: {error}")
            continue

        if parsed:
            obj = _dict_to_dataclass(section, parsed)
            if section == "analysis":
                result.analyst_ratings = obj
            elif section == "earnings":
                result.earnings = obj
            elif section == "predictions":
                result.predictions = obj
            elif section == "historical_data":
                result.historical = obj

        # Polite sleep between requests
        time.sleep(ENRICHMENT_POLITE_SLEEP)

    # Save full result summary
    _save_enrichment_summary(result)

    logger.info(f"[DONE] Enrichment complete for {ticker}. Errors: {len(result.errors)}")
    return result


def enrich_portfolio_tickers(
    tickers: dict[str, str],
    sections: Optional[list[str]] = None,
    use_cache: bool = True,
) -> dict[str, EnrichmentResult]:
    """
    Enrich multiple tickers from the portfolio.

    Args:
        tickers: Dict of {asset_name: ticker_symbol}
        sections: Sections to fetch per ticker
        use_cache: Whether to use cache

    Returns:
        Dict of {ticker: EnrichmentResult}
    """
    results = {}
    total = len(tickers)

    for i, (name, ticker) in enumerate(tickers.items(), 1):
        if not ticker or ticker == "":
            logger.warning(f"[SKIP] No ticker for {name}")
            continue

        print(f"  [{i}/{total}] Enriching {name} ({ticker})...")
        result = enrich_ticker(ticker, asset_name=name, sections=sections, use_cache=use_cache)
        results[ticker] = result

    return results


def get_cached_enrichment(ticker: str) -> Optional[EnrichmentResult]:
    """
    Retrieve the most recent cached enrichment for a ticker.

    Returns None if no cached data exists.
    """
    _setup_enrichment_db()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT full_result_json FROM enrichment_summary WHERE ticker = ?",
        (ticker,)
    )
    row = cur.fetchone()
    conn.close()

    if not row or not row[0]:
        return None

    try:
        data = json.loads(row[0])
        result = EnrichmentResult(
            ticker=data.get("ticker", ticker),
            asset_name=data.get("asset_name", ""),
            enrichment_timestamp=data.get("enrichment_timestamp", ""),
            errors=data.get("errors", []),
        )
        if "analyst_ratings" in data and data["analyst_ratings"]:
            result.analyst_ratings = AnalystRatings(**data["analyst_ratings"])
        if "earnings" in data and data["earnings"]:
            result.earnings = EarningsData(**data["earnings"])
        if "predictions" in data and data["predictions"]:
            result.predictions = PredictionData(**data["predictions"])
        if "historical" in data and data["historical"]:
            result.historical = HistoricalData(**data["historical"])
        return result
    except Exception as e:
        logger.error(f"Failed to deserialize cached enrichment for {ticker}: {e}")
        return None