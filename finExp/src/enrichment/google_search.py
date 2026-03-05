"""
Google Enterprise Web Search grounding for stock-related queries.

Used when a user asks a question about a stock that requires real-time
information beyond what's in the database or Perplexity Finance cache.
"""

import os
import re
from typing import Optional

from src.utils.logger import setup_logger

logger = setup_logger("GoogleSearch")


def _init_search_client():
    """Initialize the Gemini client for Google Search grounding."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
        from google import genai
        from google.genai import types
        from google.genai.types import HttpOptions
    except ImportError as e:
        logger.error(f"Missing AI dependencies: {e}")
        return None, None, None

    base_url = os.getenv("NEXUS_BASE_URL")
    api_key = os.getenv("NEXUS_API_KEY")
    model_id = os.getenv("TEXT_MODEL", "gemini-3-pro-preview")

    if not api_key:
        logger.error("NEXUS_API_KEY not set.")
        return None, None, None

    client = genai.Client(
        http_options=HttpOptions(base_url=base_url) if base_url else None,
        api_key=api_key,
        vertexai = True,  # Use Vertex AI Gemini models
    )

    return client, model_id, types


def google_search_stock_query(
    question: str,
    ticker: Optional[str] = None,
    context: str = "",
) -> dict:
    """
    Answer a stock-related question using Google Enterprise Web Search grounding.

    Args:
        question: The user's natural language question
        ticker: Optional ticker symbol for context
        context: Optional additional context (e.g. cached enrichment data)

    Returns:
        Dict with keys: answer, sources, grounding_metadata
    """
    client, model_id, types_mod = _init_search_client()
    if not client:
        return {
            "answer": "Google Search client not available. Check API configuration.",
            "sources": [],
            "grounding_metadata": None,
        }

    # Build a contextual prompt
    ticker_context = f" (ticker: {ticker})" if ticker else ""
    enrichment_context = f"\n\nCached financial data for context:\n{context}" if context else ""

    prompt = f"""You are a knowledgeable financial analyst assistant.
Answer the following question about a stock{ticker_context} using the most current information available.
Provide specific numbers, dates, and sources when possible.
{enrichment_context}

Question: {question}
"""

    logger.info(f"[SEARCH] Querying: {question[:80]}...")

    try:
        config = types_mod.GenerateContentConfig(
            tools=[
                types_mod.Tool(enterprise_web_search=types_mod.EnterpriseWebSearch())
            ],
        )

        response = client.models.generate_content(
            model=model_id,
            contents=prompt,
            config=config,
        )

        # Extract answer text
        answer_parts = []
        for part in response.candidates[0].content.parts:
            if hasattr(part, "text") and part.text:
                answer_parts.append(part.text)
        answer = "\n".join(answer_parts)

        # Extract grounding metadata
        grounding = response.candidates[0].grounding_metadata
        sources = []
        if grounding:
            # Extract source URLs if available
            if hasattr(grounding, "grounding_chunks"):
                for chunk in grounding.grounding_chunks:
                    if hasattr(chunk, "web") and chunk.web:
                        sources.append({
                            "title": getattr(chunk.web, "title", ""),
                            "uri": getattr(chunk.web, "uri", ""),
                        })
            elif hasattr(grounding, "search_entry_point"):
                sources.append({"title": "Google Search", "uri": ""})

        logger.info(f"[SEARCH] Got answer ({len(answer)} chars), {len(sources)} sources")

        return {
            "answer": answer,
            "sources": sources,
            "grounding_metadata": str(grounding) if grounding else None,
        }

    except Exception as e:
        logger.error(f"[SEARCH] Failed: {e}")
        return {
            "answer": f"Search failed: {e}",
            "sources": [],
            "grounding_metadata": None,
        }


def is_stock_query(question: str) -> tuple[bool, Optional[str]]:
    """
    Detect if a question is about a specific stock and extract the ticker if possible.

    Returns:
        (is_stock_related, detected_ticker_or_name)
    """
    question_lower = question.lower()

    # Common stock query patterns
    stock_keywords = [
        "stock", "share", "price", "ticker", "buy", "sell",
        "dividend", "earnings", "analyst", "target", "forecast",
        "prediction", "revenue", "eps", "pe ratio", "market cap",
        "52 week", "52-week", "ipo", "split",
    ]

    has_stock_keyword = any(kw in question_lower for kw in stock_keywords)

    # Try to detect ticker symbols (1-5 uppercase letters)
    ticker_match = re.search(r'\b([A-Z]{1,5}(?:\.[A-Z]{2})?)\b', question)
    detected_ticker = ticker_match.group(1) if ticker_match else None

    # Also check for common company names from the portfolio
    from config.ticker_map import TICKER_MAP
    for name, ticker in TICKER_MAP.items():
        if name.lower() in question_lower:
            return True, ticker

    return has_stock_keyword or (detected_ticker is not None), detected_ticker