# src/analysis/advanced_roles.py
import os
import json
import sqlite3
import boto3
from pathlib import Path
from config.settings import DATA_OUTPUT_DIR

def _init_claude_client():
    """Initialize the Bedrock client for Claude 4.6 Opus."""
    token = os.getenv('AWS_BEARER_TOKEN_BEDROCK')
    if not token:
        print("[ERROR] AWS_BEARER_TOKEN_BEDROCK is not set in environment.")
        return None

    try:
        client = boto3.client(
            service_name="bedrock-runtime",
            endpoint_url="https://genai-nexus.int.api.corpinter.net",
            region_name="nexus" 
        )
        return client
    except Exception as e:
        print(f"[ERROR] Failed to initialize Bedrock client: {e}")
        return None

def _gather_portfolio_context() -> str:
    """Finds the most recent dividend_results JSON AND all enriched portfolio data."""
    context_parts = ["--- ENTIRE PORTFOLIO DATA ---"]
    
    # 1. Load Dividend / Savings Goals JSON
    try:
        # Use pathlib globbing which is much more reliable
        files = list(DATA_OUTPUT_DIR.glob("dividend_results_*.json"))
        if not files:
            print("   [⚠️] No dividend_results_*.json found. Did you run /portfolio?")
            context_parts.append("[WARNING] No dividend/savings goal data found.")
        else:
            # Get the most recently modified file
            latest_file = max(files, key=lambda p: p.stat().st_mtime)
            print(f"   [✅] Found portfolio data: {latest_file.name}")
            with open(latest_file, "r", encoding="utf-8") as f:
                context_parts.append(f"\n[DIVIDEND & SAVINGS GOALS ({latest_file.name})]")
                context_parts.append(f.read())
    except Exception as e:
        print(f"   [⚠️] Error reading portfolio JSON: {e}")

    # 2. Load Enrichment Data for ALL stocks in the DB
    try:
        db_path = DATA_OUTPUT_DIR / "enrichment.db"
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cur = conn.cursor()
            cur.execute("SELECT ticker, full_result_json FROM enrichment_summary")
            rows = cur.fetchall()
            if rows:
                print(f"   [✅] Found live financial data for {len(rows)} stocks.")
                context_parts.append("\n[LIVE FINANCIAL DATA FOR PORTFOLIO HOLDINGS]")
                for row in rows:
                    context_parts.append(f"\n--- {row[0]} ---")
                    context_parts.append(row[1])
            conn.close()
        else:
            print("   [⚠️] enrichment.db not found. Did you run /enrich_all?")
    except Exception as e:
        print(f"   [⚠️] Error reading enrichment DB: {e}")

    return "\n".join(context_parts)

def _gather_ticker_context(ticker: str) -> str:
    """Pulls everything we know about a specific ticker from all 3 databases."""
    context_parts = [f"--- DATA CONTEXT FOR {ticker} ---"]
    data_found = False

    # 1. Enrichment Data
    try:
        db_path = DATA_OUTPUT_DIR / "enrichment.db"
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cur = conn.cursor()
            cur.execute("SELECT full_result_json FROM enrichment_summary WHERE ticker = ?", (ticker,))
            row = cur.fetchone()
            if row and row[0]:
                print(f"   [✅] Found live financial data for {ticker}")
                context_parts.append("\n[LIVE FINANCIAL DATA (Analyst Ratings, Earnings, Predictions)]")
                context_parts.append(row[0])
                data_found = True
            conn.close()
    except Exception:
        pass

    # 2. Forum Sentiment
    try:
        db_path = DATA_OUTPUT_DIR / "analysis.db"
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cur = conn.cursor()
            cur.execute("""
                SELECT p.post_date, sm.sentiment, sm.context 
                FROM stock_mentions sm 
                JOIN posts p ON sm.post_id = p.id 
                WHERE sm.ticker = ? OR sm.stock_name LIKE ?
                ORDER BY p.post_date DESC LIMIT 10
            """, (ticker, f"%{ticker}%"))
            rows = cur.fetchall()
            if rows:
                print(f"   [✅] Found forum sentiment for {ticker}")
                context_parts.append("\n[RETAIL INVESTOR SENTIMENT (Forum Posts)]")
                for r in rows:
                    context_parts.append(f"- Date: {r[0]} | Sentiment: {r[1]} | Context: {r[2]}")
                data_found = True
            conn.close()
    except Exception:
        pass

    # 3. Congress Trades
    try:
        db_path = DATA_OUTPUT_DIR / "congress_trades.db"
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            cur = conn.cursor()
            cur.execute("""
                SELECT trade_date, politician_name, party, transaction_type, amount 
                FROM politician_trades 
                WHERE asset LIKE ?
                ORDER BY trade_date DESC LIMIT 10
            """, (f"%{ticker}%",))
            rows = cur.fetchall()
            if rows:
                print(f"    Found congressional trades for {ticker}")
                context_parts.append("\n[CONGRESSIONAL TRADES]")
                for r in rows:
                    context_parts.append(f"- {r[0]}: {r[1]} ({r[2]}) {r[3]} {r[4]}")
                data_found = True
            conn.close()
    except Exception:
        pass

    if not data_found:
        print(f"   [⚠️] No data found in any database for {ticker}.")
        context_parts.append("[WARNING] No data was found for this ticker in the local databases.")

    return "\n".join(context_parts)
def generate_advanced_report(role: str, target: str, output_file: Path = None) -> str:
    """
    Streams Claude output and writes chunks immediately to console and markdown file.
    Safe against timeouts — already streamed text remains saved.
    """

    client = _init_claude_client()
    if not client:
        return "Failed to connect to Claude."

    print(f"   Gathering cross-database context for {target.upper()}...")

    if target.strip().lower() == "portfolio":
        context = _gather_portfolio_context()
    else:
        context = _gather_ticker_context(target.upper())

    role_prompts = {
        "financial_analysis": "You are an expert Financial Analyst. Build comps, DCF summaries, and 3-statement financial overviews based on the provided data.",
        "investment_banking": "You are an Investment Banker. Draft a brief CIM/teaser, build a buyer list, and outline merger profiles based on the provided data.",
        "equity_research": "You are an Equity Research Analyst. Write an initiating coverage report, track catalysts, and state an investment thesis based on the provided data.",
        "private_equity": "You are a Private Equity Associate. Screen this deal, run a due diligence checklist, analyze unit economics, and draft an IC memo summary.",
        "wealth_management": "You are a Wealth Manager. Prep for a client meeting, build a financial plan, suggest rebalancing, and identify tax-loss harvesting opportunities."
    }

    system_prompt = role_prompts.get(
        role.lower(),
        "You are an expert financial advisor. Provide a comprehensive analysis."
    )

    prompt_text = f"""
{system_prompt}

Using the following internal data context, generate a professional report for {target.upper()}.

{context}

Begin your analysis:
"""

    print(f"   Starting streaming analysis...\n")

    collected = []
    file_handle = None

    try:

        if output_file:
            output_file.parent.mkdir(parents=True, exist_ok=True)
            file_handle = open(output_file, "w", encoding="utf-8")

        response = client.converse_stream(
            modelId="claude-opus-4.6",
            messages=[{"role": "user", "content": [{"text": prompt_text}]}],
        )

        stream = response.get("stream")

        for event in stream:

            if "contentBlockDelta" in event:
                delta = event["contentBlockDelta"]["delta"]
                text = delta.get("text")

                if text:

                    # PRINT IMMEDIATELY
                    print(text, end="", flush=True)

                    # SAVE IMMEDIATELY
                    if file_handle:
                        file_handle.write(text)
                        file_handle.flush()
                        os.fsync(file_handle.fileno())  # ensures OS writes to disk

                    collected.append(text)

            if "messageStop" in event:
                print("\n\n   Claude finished normally.")
                break

    except Exception as e:

        print(f"\n\n⚠️ STREAM INTERRUPTED: {e}")
        print("   Partial report already saved.")

    finally:

        if file_handle:
            file_handle.close()

    return "".join(collected)