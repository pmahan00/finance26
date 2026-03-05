## 🚀 The finExp Interactive Terminal (REPL)

The core of this project is the interactive terminal. It acts as a personal, AI-powered Bloomberg Terminal, allowing you to seamlessly navigate between retail sentiment (forums), congressional trades, live market data, and deep financial reporting.

To launch the terminal, ensure your databases are populated, then run:
```bash
python src/query.py

🧠 Architecture: Gemini vs. Claude Opus
This terminal utilizes a dual-model architecture to give you the best of both worlds:
Google Gemini (Data Engineer): Handles fast, structured tasks. It writes SQL queries to search your local databases and scrapes the web for live financial data.
Claude 4.6 Opus (Financial Analyst): Handles deep reasoning. When you request a /report, Python gathers all data across all databases for a specific stock, bundles it into a dossier, and hands it to Claude to write a professional, formatting-rich financial report.
🛠️ Terminal Commands
1. Context Switching: /db
By default, any natural language question you type is translated into SQL and run against your active database. Use /db to switch your context.
Usage: /db <database_name>
Available DBs: wallstreet (forum sentiment), congress (politician trades), enrichment (live financial data).
Example:
[finExp | wallstreet]> /db congress
   ✅ Switched context to: congress database.
[finExp | congress]> Which politicians bought defense stocks recently?

2. Live Data Fetching: /enrich & /enrich_all
Need live data for a stock you just discovered? The /enrich command pauses the terminal, scrapes Perplexity Finance for Analyst Ratings, Earnings, and Predictions, and saves it to your enrichment.db.
Usage: /enrich <ticker>
Example:
[finExp | wallstreet]> /enrich RHM.DE

3. Portfolio Analysis: /portfolio
Instantly run your dividend calculator and savings goals based on live Yahoo Finance prices.
Usage: /portfolio
Example:
[finExp | enrichment]> /portfolio
--- PORTFOLIO SUMMARY ---
  Total Monthly Investment: €681.00
  Avg Dividend Yield (TTM): 1.44%

4. Deep AI Reporting: /report
This is the crown jewel. It pulls data from all three databases (Forum Sentiment + Congress Trades + Live Financials) and feeds it to Claude 4.6 Opus to generate a professional report based on a specific financial persona.
Usage: /report <role> <ticker>
Available Roles:
financial_analysis (Comps, DCF summaries)
investment_banking (Teasers, buyer lists)
equity_research (Initiating coverage, catalysts)
private_equity (Due diligence, unit economics)
wealth_management (Client prep, rebalancing)

Example:
code
Text
[finExp | wallstreet]> /report equity_research NVDA
[🧠] Gathering cross-database context for NVDA...
[🧠] Sending data to Claude 4.6 Opus for Equity Research...
📄 --- EQUITY RESEARCH REPORT: NVDA ---
(Claude outputs a massive, highly detailed investment thesis)


 Natural Language Querying
If you don't use a / command, the terminal assumes you are asking a question about the data in your currently active /db.
Example:
code
Text
[finExp | wallstreet]> What are the top 3 most debated stocks this week?
[SQL] SELECT stock_name, COUNT(*) FROM stock_mentions GROUP BY stock_name ORDER BY COUNT(*) DESC LIMIT 3;
🤖 Answer: The top 3 most debated stocks are Rheinmetall, Clinuvel, and Verbio.