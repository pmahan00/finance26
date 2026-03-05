# src/query.py
import os
import sqlite3
import argparse
import sys
import datetime
from pathlib import Path
from dotenv import load_dotenv

# Ensure project root is on sys.path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from google import genai
    from google.genai import types
    from google.genai.types import HttpOptions
except Exception as e:
    genai = None
    types = None
    HttpOptions = None

from config.settings import DATA_OUTPUT_DIR

# Default DBs under data/output
DEFAULT_ANALYSIS_DB = str(DATA_OUTPUT_DIR / "analysis.db")
DEFAULT_CONGRESS_DB = str(DATA_OUTPUT_DIR / "congress_trades.db")
DEFAULT_ENRICHMENT_DB = str(DATA_OUTPUT_DIR / "enrichment.db")

def resolve_db_path(db_choice: str | None, db_path: str | None) -> str | None:
    if db_path:
        return db_path
    if db_choice in ("analysis", "wallstreet"):
        return DEFAULT_ANALYSIS_DB
    if db_choice == "congress":
        return DEFAULT_CONGRESS_DB
    if db_choice == "enrichment":
        return DEFAULT_ENRICHMENT_DB
    return None

def get_database_schema(db_path: str) -> str | None:
    if not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    tables = cur.fetchall()
    schema_str = ""
    for (table_name,) in tables:
        cur.execute(f"PRAGMA table_info({table_name});")
        columns = cur.fetchall()
        col_defs = [f"{col[1]} ({col[2]})" for col in columns]
        schema_str += f"Table: {table_name}\nColumns: {', '.join(col_defs)}\n\n"
    conn.close()
    return schema_str or None

def init_llm():
    load_dotenv()
    base_url = os.getenv("NEXUS_BASE_URL")
    api_key = os.getenv("NEXUS_API_KEY")
    model_id = os.getenv("TEXT_MODEL", "gemini-3-pro-preview")
    if not api_key or genai is None or types is None:
        print("[ERROR] LLM client not available. Ensure google-genai is installed and NEXUS_API_KEY is set.")
        return None, None, None
    client = genai.Client(
        http_options=HttpOptions(base_url=base_url) if base_url else None,
        api_key=api_key,
    )
    return client, model_id, types

def llm_write_sql(client, model_id, types, schema: str, question: str) -> str:
    prompt = f"""
You are an expert SQLite developer.
Given this database schema:
{schema}

Write a single valid SQLite query to answer the user's question below.
- Return ONLY the raw SQL (no markdown, no comments, no explanations).
- Use proper table/column names exactly as in the schema.

Question: "{question}"
"""
    resp = client.models.generate_content(
        model=model_id,
        contents=[prompt],
        config=types.GenerateContentConfig(temperature=0.0)
    )
    sql_query = (resp.text or "").strip()
    sql_query = sql_query.replace("```sql", "").replace("```", "").strip()
    return sql_query

def run_sql(db_path: str, sql_query: str):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(sql_query)
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description] if cur.description else []
    conn.close()
    return cols, rows

def llm_explain_results(client, model_id, types, question: str, columns: list[str], rows: list[tuple]) -> str:
    prompt = f"""
You are a helpful financial assistant.
The user asked: "{question}"

Here is the SQL result from the local database:
Columns: {columns}
Data: {rows}

Provide a clear, concise answer based ONLY on this data.
If the result seems empty or insufficient, say so and suggest a more precise question.
"""
    resp = client.models.generate_content(
        model=model_id,
        contents=[prompt],
        config=types.GenerateContentConfig(temperature=0.3)
    )
    return (resp.text or "").strip()

def print_help():
    print("""
    =========================================================
    🚀 finExp Interactive Terminal
    =========================================================
    /help             : Show this menu
    /db <name>        : Switch active database (wallstreet, congress, enrichment)
    /enrich <ticker>  : Fetch live financial data for a stock (e.g., /enrich NVDA)
    /enrich_all       : Fetch live data for your entire portfolio
    /portfolio        : Run full portfolio & dividend analysis
    /report <role> <t>: Generate a deep Claude 4.6 Opus report.
                        Roles: financial_analysis, investment_banking, 
                               equity_research, private_equity, wealth_management
                        Example: /report equity_research NVDA
                        Example: /report wealth_management portfolio
    /exit or /quit    : Close the terminal
    
    [Querying]
    Just type your question normally to query the active database!
    =========================================================
    """)

def handle_query(question: str, db_path: str, client, model_id, types, sql_only: bool):
    schema = get_database_schema(db_path)
    if not schema:
        print(f"   ❌ Could not read schema for {db_path}. Is the database empty?")
        return

    try:
        sql = llm_write_sql(client, model_id, types, schema, question)
        print(f"   [SQL] {sql}")
        
        if not sql:
            print("   ❌ Could not generate SQL for the question.")
            return
        if sql_only:
            return
            
        cols, rows = run_sql(db_path, sql)
        ans = llm_explain_results(client, model_id, types, question, cols, rows)
        
        print("\n🤖 Answer\n" + "-" * 50)
        print(ans)
        print("-" * 50)
    except Exception as e:
        print(f"   ❌ Error: {e}")

def interactive_loop(initial_db_path: str, client, model_id, types, sql_only: bool):
    from src.main import run_dividend_pipeline, run_enrichment
    
    db_map = {
        "wallstreet": DEFAULT_ANALYSIS_DB,
        "analysis": DEFAULT_ANALYSIS_DB,
        "congress": DEFAULT_CONGRESS_DB,
        "enrichment": DEFAULT_ENRICHMENT_DB
    }
    
    active_db_name = "wallstreet"
    for name, path in db_map.items():
        if path == initial_db_path:
            active_db_name = name
            break
            
    active_db_path = initial_db_path

    print_help()

    while True:
        prompt_str = f"\n[finExp | {active_db_name}]> "
        user_input = input(prompt_str).strip()
        
        if not user_input:
            continue
            
        if user_input.lower() in ("/exit", "/quit", "exit", "quit"):
            print("Goodbye! 👋")
            break
            
        # --- COMMAND ROUTER ---
        if user_input.startswith("/"):
            parts = user_input.split(" ", 1)
            cmd = parts[0].lower()
            args = parts[1].strip() if len(parts) > 1 else ""
            
            if cmd == "/help":
                print_help()
                
            elif cmd == "/db":
                if args in db_map:
                    active_db_name = args
                    active_db_path = db_map[args]
                    print(f"   ✅ Switched context to: {active_db_name} database.")
                else:
                    print(f"   ❌ Unknown database '{args}'. Available: {', '.join(set(db_map.keys()))}")
                    
            elif cmd == "/enrich":
                if not args:
                    print("   ❌ Please provide a ticker. Example: /enrich NVDA")
                else:
                    run_enrichment(ticker=args.upper())
                    
            elif cmd == "/enrich_all":
                run_enrichment(all_portfolio=True)
                
            elif cmd == "/portfolio":
                run_dividend_pipeline(skip_market=False)
                
            elif cmd == "/report":
                args_split = args.split(" ", 1)
                if len(args_split) < 2:
                    print("   ❌ Usage: /report <role> <ticker_or_portfolio>")
                    print("   Roles: financial_analysis, investment_banking, equity_research, private_equity, wealth_management")
                else:
                    role = args_split[0].lower()
                    target = args_split[1].upper()
                    try:
                        from src.analysis.advanced_roles import generate_advanced_report
                        
                        report = generate_advanced_report(role, target)
                        
                        print(f"\n📄 --- {role.replace('_', ' ').upper()} REPORT: {target} ---")
                        print(report)
                        print("-" * 60)
                        
                        # --- SAVE REPORT TO FILE ---
                        reports_dir = DATA_OUTPUT_DIR / "reports"
                        reports_dir.mkdir(parents=True, exist_ok=True)
                        
                        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                        filename = f"{timestamp}_{role}_{target}.md"
                        filepath = reports_dir / filename
                        
                        with open(filepath, "w", encoding="utf-8") as f:
                            f.write(f"# {role.replace('_', ' ').upper()} REPORT: {target}\n")
                            f.write(f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                            f.write(report)
                            
                        print(f"   💾 Report successfully saved to: {filepath}")
                        
                    except ImportError as e:
                        print(f"   ❌ Error loading Claude module: {e}")
                
            else:
                print(f"   ❌ Unknown command: {cmd}. Type /help for a list of commands.")
                
        # --- STANDARD QUERY ---
        else:
            handle_query(user_input, active_db_path, client, model_id, types, sql_only)

def main():
    parser = argparse.ArgumentParser(description="finExp Interactive Terminal")
    parser.add_argument("--db", choices=["analysis", "congress", "enrichment", "wallstreet"], default="wallstreet", help="Starting database")
    parser.add_argument("--sql-only", action="store_true", help="Only generate SQL, do not execute/explain")
    parser.add_argument("--model", type=str, help="Override model ID (env TEXT_MODEL otherwise)")
    args = parser.parse_args()

    db_path = resolve_db_path(args.db, None) or DEFAULT_ANALYSIS_DB

    client, model_id, types_mod = init_llm()
    if args.model:
        model_id = args.model
    if not client:
        return

    interactive_loop(db_path, client, model_id, types_mod, sql_only=args.sql_only)

if __name__ == "__main__":
    main()