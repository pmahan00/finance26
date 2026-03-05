"""
Mapping from human-readable portfolio asset names to Yahoo Finance ticker symbols.
Add new assets here when updating portfolio.csv.
"""

TICKER_MAP: dict[str, str] = {
    "Allianz": "ALV.DE",
    "ASML Holding": "ASML.AS",
    "Costco Wholesale": "COST",
    "Ethereum": "ETH-USD",
    "Friedrich Vorwerk Group": "VH2.DE",
    "Invesco S&P 500 (Dist)": "SPYD.DE",
    "iShares MSCI ACWI (Acc)": "IUSQ.DE",
    "L'Oreal": "OR.PA",
    "Main Street Capital Co": "MAIN",
    "MasterCard A": "MA",
    "NVIDIA": "NVDA",
    "Rheinmetall": "RHM.DE",
    "Taiwan Semiconductor Manufact. ADR": "TSM",
    "Tesla": "TSLA",
    "UNILEVER PLC": "UNA.AS",
    "VanEck Uranium and Nuclear Technologies (Acc)": "NUCL",
    "Xtrackers II EUR Overnight Rate Swap (Acc)": "XEON.DE",
}