"""
Portfolio CSV loader.
Reads the user's savings-plan CSV and maps each asset to a Yahoo Finance ticker.
"""

import pandas as pd
from config.ticker_map import TICKER_MAP
from src.utils.logger import setup_logger

logger = setup_logger("Dataloader")


def load_portfolio(csv_path: str) -> pd.DataFrame:
    """
    Load portfolio CSV and append Yahoo Finance tickers.

    Expected CSV columns: Asset, Amount (€), Frequency, Status
    Adds column: Ticker (from TICKER_MAP; None if unmapped)

    Raises FileNotFoundError if csv_path does not exist.
    """
    logger.info(f"Loading portfolio from: {csv_path}")
    df = pd.read_csv(csv_path)

    required_cols = {"Asset", "Amount (€)"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Portfolio CSV missing required columns: {missing}")

    df["Ticker"] = df["Asset"].map(TICKER_MAP)

    unmapped = df[df["Ticker"].isna()]["Asset"].tolist()
    if unmapped:
        logger.warning(f"No ticker mapping for: {unmapped}. Add them to config/ticker_map.py")

    df["Amount (€)"] = pd.to_numeric(df["Amount (€)"], errors="coerce").fillna(0.0)

    logger.info(f"Loaded {len(df)} assets, {len(df) - len(unmapped)} mapped to tickers")
    return df