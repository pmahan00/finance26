"""
Configuration for Perplexity Finance URL templates and enrichment settings.
"""

# Perplexity Finance URL templates — {ticker} will be replaced with the actual ticker symbol
PERPLEXITY_FINANCE_URLS = {
    "analysis": "https://www.perplexity.ai/finance/{ticker}/analysis",
    "historical_data": "https://www.perplexity.ai/finance/{ticker}/historical-data?interval=1week",
    "earnings": "https://www.perplexity.ai/finance/{ticker}/earnings",
    "predictions": "https://www.perplexity.ai/finance/{ticker}/predictions",
}

# Which enrichment sections to fetch by default
DEFAULT_ENRICHMENT_SECTIONS = ["analysis", "earnings", "predictions"]

# Cache TTL in hours — avoid re-fetching if data is recent
ENRICHMENT_CACHE_TTL_HOURS = 6

# Rate limiting between Perplexity URL fetches (seconds)
ENRICHMENT_POLITE_SLEEP = 1.0