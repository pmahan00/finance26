# src/analysis/prompt_manager.py
import os
import json
import sqlite3
import re
from datetime import datetime
from config.settings import DATA_OUTPUT_DIR  # use central settings

DB_PATH = str(DATA_OUTPUT_DIR / "analysis.db")

def setup_analysis_tables():
    os.makedirs(DATA_OUTPUT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS market_sentiment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_date DATE,
            overall_sentiment TEXT,
            macro_view TEXT,
            micro_view TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_mentions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_date DATE,
            company_name TEXT,
            sentiment TEXT,
            key_drivers TEXT
        )
    ''')
    conn.commit()
    conn.close()
    print(f"[DB] Database initialized at: {DB_PATH}")

def save_analysis_to_db(analysis_json):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")

    try:
        cursor.execute('''
            INSERT INTO market_sentiment (analysis_date, overall_sentiment, macro_view, micro_view)
            VALUES (?, ?, ?, ?)
        ''', (
            today,
            analysis_json.get("overall_sentiment", ""),
            analysis_json.get("macro_view", ""),
            analysis_json.get("micro_view", "")
        ))

        stocks = analysis_json.get("stocks", [])
        for stock in stocks:
            cursor.execute('''
                INSERT INTO stock_mentions (analysis_date, company_name, sentiment, key_drivers)
                VALUES (?, ?, ?, ?)
            ''', (
                today,
                stock.get("company", ""),
                stock.get("sentiment", ""),
                stock.get("key_drivers", "")
            ))
        conn.commit()
        print(f"[DB] Successfully saved analysis to database! ({len(stocks)} stocks logged)")
    except Exception as e:
        print(f"[DB ERROR] Failed to save analysis: {e}")
    finally:
        conn.close()

def analyze_forum_posts(json_filepath: str):
    # Lazy imports so module import doesn’t fail if deps are missing
    try:
        from dotenv import load_dotenv
        load_dotenv()
        from google import genai
        from google.genai import types
        from google.genai.types import HttpOptions
    except Exception as e:
        print(f"[ERROR] AI Analysis dependencies missing: {e}")
        print("Hint: ensure the google-genai SDK is installed and available.")
        return None

    if not os.path.exists(json_filepath):
        print(f"[ERROR] Cannot analyze. File not found: {json_filepath}")
        print("Hint: Try running with --ingest first to download today's posts.")
        return None

    with open(json_filepath, "r", encoding="utf-8") as f:
        posts = json.load(f)
    if not posts:
        print("[INFO] No posts to analyze.")
        return None

    posts_text = "\n\n".join([f"Date: {p['date']}\nContent: {p['content']}" for p in posts])

    prompt = f"""
    You are an expert financial analyst. Analyze the following German forum posts.
    You MUST respond with ONLY a valid JSON object. Do not include markdown formatting.
    Use this exact JSON structure:
    {{
        "overall_sentiment": "Cautiously Neutral / Bullish / Bearish",
        "macro_view": "Summary of macro economic themes discussed...",
        "micro_view": "Summary of micro/stock-picker themes discussed...",
        "stocks": [
            {{
                "company": "Company Name",
                "sentiment": "Positive / Negative / Neutral",
                "key_drivers": "Why are they talking about it?"
            }}
        ]
    }}
    Here are the posts:
    {posts_text}
    """

    base_url = os.getenv("NEXUS_BASE_URL")
    api_key = os.getenv("NEXUS_API_KEY")
    model_id = os.getenv("TEXT_MODEL", "gemini-3-pro-preview")

    if not api_key:
        print("[ERROR] NEXUS_API_KEY not set in environment.")
        return None

    print(f"\n[AI ANALYSIS] Sending {len(posts)} posts to {model_id} for JSON analysis...")

    try:
        client = genai.Client(
            http_options=HttpOptions(base_url=base_url) if base_url else None,
            api_key=api_key,
        )
        response = client.models.generate_content(
            model=model_id,
            contents=[prompt],
            config=types.GenerateContentConfig(temperature=0.1)
        )

        raw_text = response.text
        m = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if not m:
            print(f"[ERROR] Could not find JSON in the AI response. Raw output:\n{raw_text}")
            return None

        analysis_data = json.loads(m.group(0))
        setup_analysis_tables()
        save_analysis_to_db(analysis_data)

        print("\n[SUCCESS] AI Analysis complete and stored in database.")
        return analysis_data

    except json.JSONDecodeError as e:
        print(f"[ERROR] AI did not return valid JSON. Error: {e}")
        return None
    except Exception as e:
        print(f"[ERROR] AI Analysis failed: {e}")
        return None