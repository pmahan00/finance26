"""
SQLite storage for LLM analysis results.
Single database file, multiple tables for different analysis types.
"""

import sqlite3
import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional
from src.utils.logger import setup_logger

logger = setup_logger("Database")

# Default path
DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "output" / "analysis.db"


def _post_hash(date: str, content: str) -> str:
    """Create a unique hash for a post to avoid duplicate analysis."""
    return hashlib.sha256(f"{date}|{content[:200]}".encode()).hexdigest()[:16]


class AnalysisDB:
    """SQLite storage for forum post analysis results."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = str(db_path or DEFAULT_DB_PATH)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # dict-like access
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_tables(self):
        """Create tables if they don't exist."""
        with self._connect() as conn:
            conn.executescript("""
                -- Raw scraped posts (source of truth)
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_hash TEXT UNIQUE NOT NULL,
                    scrape_date TEXT NOT NULL,
                    post_date TEXT NOT NULL,
                    page INTEGER,
                    content TEXT NOT NULL,
                    source_file TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                );

                -- Sentiment analysis results (per post)
                CREATE TABLE IF NOT EXISTS sentiment_analysis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id INTEGER NOT NULL REFERENCES posts(id),
                    overall_sentiment TEXT,
                    sentiment_score REAL,
                    emotions TEXT,          -- JSON array
                    tone_shifts TEXT,
                    sarcasm_detected TEXT,
                    sentiment_target TEXT,
                    summary TEXT,
                    model_used TEXT,
                    analyzed_at TEXT DEFAULT (datetime('now')),
                    UNIQUE(post_id, model_used)
                );

                -- Content quality analysis (per post)
                CREATE TABLE IF NOT EXISTS content_quality (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id INTEGER NOT NULL REFERENCES posts(id),
                    clarity_score INTEGER,
                    originality_score INTEGER,
                    grammar_issues TEXT,    -- JSON array
                    readability_level TEXT,
                    content_category TEXT,
                    key_topics TEXT,        -- JSON array
                    factual_claims TEXT,    -- JSON array
                    brand_safety_score INTEGER,
                    toxicity_level TEXT,
                    overall_grade TEXT,
                    summary TEXT,
                    model_used TEXT,
                    analyzed_at TEXT DEFAULT (datetime('now')),
                    UNIQUE(post_id, model_used)
                );

                -- Engagement analysis (per post)
                CREATE TABLE IF NOT EXISTS engagement_analysis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id INTEGER NOT NULL REFERENCES posts(id),
                    hook_strength INTEGER,
                    cta_present INTEGER,
                    cta_details TEXT,
                    shareability_score INTEGER,
                    controversy_level TEXT,
                    relatability_score INTEGER,
                    hashtag_effectiveness TEXT,
                    optimal_platform TEXT,
                    predicted_engagement TEXT,
                    improvement_suggestions TEXT,  -- JSON array
                    summary TEXT,
                    model_used TEXT,
                    analyzed_at TEXT DEFAULT (datetime('now')),
                    UNIQUE(post_id, model_used)
                );

                -- Aggregate forum analysis (per scrape batch)
                CREATE TABLE IF NOT EXISTS forum_analysis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scrape_date TEXT NOT NULL,
                    source_file TEXT,
                    post_count INTEGER,
                    market_sentiment TEXT,
                    stocks_mentioned TEXT,      -- JSON: [{name, sentiment}, ...]
                    recurring_themes TEXT,      -- JSON array
                    most_debated_stock TEXT,
                    full_analysis_text TEXT,    -- raw LLM output
                    model_used TEXT,
                    analyzed_at TEXT DEFAULT (datetime('now')),
                    UNIQUE(source_file, model_used)
                );

                -- Stock mentions extracted from posts (for easy querying)
                CREATE TABLE IF NOT EXISTS stock_mentions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id INTEGER NOT NULL REFERENCES posts(id),
                    stock_name TEXT NOT NULL,
                    ticker TEXT,
                    sentiment TEXT,
                    context TEXT,
                    UNIQUE(post_id, stock_name)
                );

                -- Indexes for common queries
                CREATE INDEX IF NOT EXISTS idx_posts_date ON posts(post_date);
                CREATE INDEX IF NOT EXISTS idx_posts_hash ON posts(post_hash);
                CREATE INDEX IF NOT EXISTS idx_sentiment_score ON sentiment_analysis(sentiment_score);
                CREATE INDEX IF NOT EXISTS idx_stock_name ON stock_mentions(stock_name);
                CREATE INDEX IF NOT EXISTS idx_forum_date ON forum_analysis(scrape_date);
            """)
        logger.info(f"Database initialized: {self.db_path}")

    # ── Post Management ──────────────────────────────────────────────

    def upsert_post(self, post: dict, source_file: str = "") -> int:
        """
        Insert a post if it doesn't exist. Returns the post ID.

        Args:
            post: dict with keys 'date', 'content', 'page'
            source_file: path to the source JSON file
        """
        ph = _post_hash(post["date"], post["content"])
        scrape_date = datetime.now().strftime("%Y-%m-%d")

        with self._connect() as conn:
            # Try to find existing
            row = conn.execute(
                "SELECT id FROM posts WHERE post_hash = ?", (ph,)
            ).fetchone()

            if row:
                return row["id"]

            cursor = conn.execute(
                """INSERT INTO posts (post_hash, scrape_date, post_date, page, content, source_file)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (ph, scrape_date, post["date"], post.get("page"), post["content"], source_file),
            )
            return cursor.lastrowid

    def upsert_posts_from_file(self, json_filepath: str) -> list[int]:
        """Load posts from a scraped JSON file and insert them. Returns list of post IDs."""
        with open(json_filepath, "r", encoding="utf-8") as f:
            posts = json.load(f)

        post_ids = []
        for post in posts:
            pid = self.upsert_post(post, source_file=json_filepath)
            post_ids.append(pid)

        logger.info(f"Upserted {len(post_ids)} posts from {json_filepath}")
        return post_ids

    # ── Analysis Storage ─────────────────────────────────────────────

    def save_sentiment(self, post_id: int, result: dict, model: str) -> None:
        """Save sentiment analysis result for a post."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO sentiment_analysis
                   (post_id, overall_sentiment, sentiment_score, emotions,
                    tone_shifts, sarcasm_detected, sentiment_target, summary, model_used)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    post_id,
                    result.get("overall_sentiment"),
                    result.get("sentiment_score"),
                    json.dumps(result.get("emotions", []), ensure_ascii=False),
                    result.get("tone_shifts"),
                    result.get("sarcasm_detected"),
                    result.get("sentiment_target"),
                    result.get("summary"),
                    model,
                ),
            )

    def save_content_quality(self, post_id: int, result: dict, model: str) -> None:
        """Save content quality analysis result for a post."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO content_quality
                   (post_id, clarity_score, originality_score, grammar_issues,
                    readability_level, content_category, key_topics, factual_claims,
                    brand_safety_score, toxicity_level, overall_grade, summary, model_used)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    post_id,
                    result.get("clarity"),
                    result.get("originality"),
                    json.dumps(result.get("grammar_issues", []), ensure_ascii=False),
                    result.get("readability_level"),
                    result.get("content_category"),
                    json.dumps(result.get("key_topics", []), ensure_ascii=False),
                    json.dumps(result.get("factual_claims", []), ensure_ascii=False),
                    result.get("brand_safety"),
                    result.get("toxicity_level"),
                    result.get("overall_grade"),
                    result.get("summary"),
                    model,
                ),
            )

    def save_engagement(self, post_id: int, result: dict, model: str) -> None:
        """Save engagement analysis result for a post."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO engagement_analysis
                   (post_id, hook_strength, cta_present, cta_details, shareability_score,
                    controversy_level, relatability_score, hashtag_effectiveness,
                    optimal_platform, predicted_engagement, improvement_suggestions,
                    summary, model_used)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    post_id,
                    result.get("hook_strength"),
                    1 if result.get("cta_present") else 0,
                    result.get("cta_details"),
                    result.get("shareability"),
                    result.get("controversy_level"),
                    result.get("relatability"),
                    result.get("hashtag_effectiveness"),
                    result.get("optimal_platform"),
                    result.get("predicted_engagement"),
                    json.dumps(result.get("improvement_suggestions", []), ensure_ascii=False),
                    result.get("summary"),
                    model,
                ),
            )

    def save_forum_analysis(
        self, source_file: str, post_count: int, analysis_text: str,
        parsed: Optional[dict] = None, model: str = ""
    ) -> None:
        """Save aggregate forum analysis for a scrape batch."""
        scrape_date = datetime.now().strftime("%Y-%m-%d")
        parsed = parsed or {}

        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO forum_analysis
                   (scrape_date, source_file, post_count, market_sentiment,
                    stocks_mentioned, recurring_themes, most_debated_stock,
                    full_analysis_text, model_used)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    scrape_date,
                    source_file,
                    post_count,
                    parsed.get("market_sentiment"),
                    json.dumps(parsed.get("stocks_mentioned", []), ensure_ascii=False),
                    json.dumps(parsed.get("recurring_themes", []), ensure_ascii=False),
                    parsed.get("most_debated_stock"),
                    analysis_text,
                    model,
                ),
            )

    def save_stock_mention(self, post_id: int, stock_name: str,
                           ticker: str = None, sentiment: str = None,
                           context: str = None) -> None:
        """Record a stock mention in a post."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO stock_mentions
                   (post_id, stock_name, ticker, sentiment, context)
                   VALUES (?, ?, ?, ?, ?)""",
                (post_id, stock_name, ticker, sentiment, context),
            )

    # ── Query Helpers ────────────────────────────────────────────────

    def get_unanalyzed_posts(self, analysis_type: str, model: str) -> list[dict]:
        """
        Get posts that haven't been analyzed yet for a given analysis type.

        Args:
            analysis_type: 'sentiment', 'content_quality', or 'engagement'
            model: model identifier to check against
        """
        table_map = {
            "sentiment": "sentiment_analysis",
            "content_quality": "content_quality",
            "engagement": "engagement_analysis",
        }
        table = table_map.get(analysis_type)
        if not table:
            raise ValueError(f"Unknown analysis type: {analysis_type}")

        with self._connect() as conn:
            rows = conn.execute(
                f"""SELECT p.id, p.post_date, p.content
                    FROM posts p
                    LEFT JOIN {table} a ON p.id = a.post_id AND a.model_used = ?
                    WHERE a.id IS NULL
                    ORDER BY p.post_date DESC""",
                (model,),
            ).fetchall()

        return [dict(r) for r in rows]

    def get_sentiment_summary(self, days: int = 7) -> list[dict]:
        """Get average sentiment scores grouped by date for the last N days."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT p.post_date, 
                          COUNT(*) as post_count,
                          AVG(s.sentiment_score) as avg_sentiment,
                          GROUP_CONCAT(DISTINCT s.overall_sentiment) as sentiments
                   FROM posts p
                   JOIN sentiment_analysis s ON p.id = s.post_id
                   WHERE p.post_date >= date('now', ?)
                   GROUP BY date(p.post_date)
                   ORDER BY p.post_date DESC""",
                (f"-{days} days",),
            ).fetchall()

        return [dict(r) for r in rows]

    def get_stock_sentiment(self, stock_name: str) -> list[dict]:
        """Get all sentiment data for a specific stock across posts."""
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT p.post_date, sm.sentiment, sm.context,
                          s.sentiment_score, s.overall_sentiment
                   FROM stock_mentions sm
                   JOIN posts p ON sm.post_id = p.id
                   LEFT JOIN sentiment_analysis s ON p.id = s.post_id
                   WHERE sm.stock_name LIKE ?
                   ORDER BY p.post_date DESC""",
                (f"%{stock_name}%",),
            ).fetchall()

        return [dict(r) for r in rows]

    def get_analysis_stats(self) -> dict:
        """Get overview statistics of what's been analyzed."""
        with self._connect() as conn:
            stats = {}
            for table in ["posts", "sentiment_analysis", "content_quality",
                          "engagement_analysis", "forum_analysis", "stock_mentions"]:
                count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                stats[table] = count
        return stats