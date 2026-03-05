# python
from src.storage import AnalysisDB

db = AnalysisDB()  # defaults to data/output/analysis.db
stats = db.get_analysis_stats()
print("DB stats:", stats)

# Optional: raw peek into some tables
import sqlite3
conn = sqlite3.connect(db.db_path)
conn.row_factory = sqlite3.Row

print("\nPosts sample:")
for row in conn.execute("SELECT id, post_date, page FROM posts ORDER BY id DESC LIMIT 5"):
    print(dict(row))

print("\nForum analysis sample:")
for row in conn.execute("SELECT id, scrape_date, post_count, market_sentiment FROM forum_analysis ORDER BY id DESC LIMIT 5"):
    print(dict(row))

conn.close()