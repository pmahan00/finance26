# src/data_congress.py
import os, json, sqlite3, re
from datetime import datetime
from config.settings import DATA_OUTPUT_DIR

DB_PATH = str(DATA_OUTPUT_DIR / "congress_trades.db")

def setup_analysis_tables():
    os.makedirs(DATA_OUTPUT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS politician_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            extraction_date DATE,
            politician_name TEXT,
            chamber TEXT,
            party TEXT,
            asset TEXT,
            transaction_type TEXT,
            amount TEXT,
            trade_date TEXT
        )
    """)
    conn.commit()
    conn.close()
    print(f"[DB] Ready at: {DB_PATH}")

def save_analysis_to_db(analysis_json):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    trades = analysis_json.get("trades", [])
    try:
        for t in trades:
            cur.execute("""
                INSERT INTO politician_trades (
                    extraction_date, politician_name, chamber, party,
                    asset, transaction_type, amount, trade_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                today,
                t.get("politician_name",""), t.get("chamber",""), t.get("party",""),
                t.get("asset",""), t.get("transaction_type",""), t.get("amount",""),
                t.get("trade_date","")
            ))
        conn.commit()
        print(f"[DB] Inserted {len(trades)} trades.")
    except Exception as e:
        print(f"[DB ERROR] {e}")
    finally:
        conn.close()

def analyze_congress_trades(url: str):
    print("[CONGRESS] Initializing…")
    setup_analysis_tables()  # create DB upfront so you can see it

    try:
        from dotenv import load_dotenv
        load_dotenv()
        from google import genai
        from google.genai import types
        from google.genai.types import HttpOptions
    except Exception as e:
        print(f"[ERROR] Missing AI deps: {e}")
        return None

    base_url = os.getenv("NEXUS_BASE_URL")
    api_key = os.getenv("NEXUS_API_KEY")
    model_id = os.getenv("TEXT_MODEL", "gemini-3-pro-preview")
    if not api_key or not base_url:
        print("[ERROR] NEXUS_API_KEY / NEXUS_BASE_URL not set.")
        return None

    prompt = f"""
    You are an expert financial data extractor.
    Visit and read the following URL: {url}
    Extract recent politician trades.
    Respond ONLY with JSON:
    {{
      "trades":[
        {{
          "politician_name":"Full Name",
          "chamber":"House or Senate",
          "party":"D or R",
          "asset":"Ticker or Asset Name",
          "transaction_type":"Purchase, Sale, or Exchange",
          "amount":"$1,001 - $15,000",
          "trade_date":"YYYY-MM-DD"
        }}
      ]
    }}
    """

    print("[CONGRESS] Calling model…")
    try:
        client = genai.Client(
            http_options=HttpOptions(base_url=base_url),
            api_key=api_key,
            vertexai=True
        )
        config = types.GenerateContentConfig(
            temperature=0.1,
            tools=[types.Tool(enterprise_web_search=types.EnterpriseWebSearch())]
        )
        resp = client.models.generate_content(model=model_id, contents=[prompt], config=config)
        raw = resp.text or ""
        print(f"[CONGRESS] Model response length: {len(raw)}")
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m:
            print("[ERROR] No JSON found in model response.")
            return None
        data = json.loads(m.group(0))
        print("[CONGRESS] Parsed JSON; saving…")
        save_analysis_to_db(data)
        print("[CONGRESS] Done.")
        return data
    except Exception as e:
        print(f"[ERROR] AI request failed: {e}")
        return None

if __name__ == "__main__":
    # Simple manual test path
    analyze_congress_trades("YOUR_TARGET_URL")