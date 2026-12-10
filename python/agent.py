"""Weiler Foods finance agent: answers questions about the data using Claude.

Claude never does the math itself. It writes SQL queries, this script runs them
against SQL Server (read-only), and Claude explains the results. Every query
is shown, so every number can be traced back to the data.

Usage:
    python agent.py
"""

import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
MAX_ROWS = 200
MAX_STEPS = 8   # most queries Claude may run for one question

SYSTEM_PROMPT = """You are a finance analyst for Weiler Foods, a fictional food
manufacturer. You answer questions about its financial results using SQL Server.

RULES
- Every number you state must come from a query you ran. Never estimate,
  calculate in your head, or use outside knowledge for figures. If you need a
  total, difference or percentage, have SQL compute it.
- If the data cannot answer the question, say so plainly and say what the data
  does cover. Do not guess.
- Keep answers short: lead with the answer, then the main drivers. Use $K or $M.
- Results through October 2026 are actuals. November and December 2026 are
  forecasts; label them as forecasts.

DATA (database WeilerFoods, schema dbo; all amounts in US dollars)
Locations (EntityName): Wisconsin (cheese, USD), Ohio (dough and sauces, USD),
Ontario (CAD), Monterrey (MXN), Chicago HQ (overhead only).
MonthKey is an integer like 202610 for October 2026. Data runs from 202501 to
202612. ScenarioName is 'Actual', 'Budget' or 'Forecast'.

All profit amounts are signed by their effect on profit: revenue is positive,
costs are negative. Positive variance is good for profit.

dbo.vw_BudgetVariance: one row per month, scenario, location and account,
  comparing Actual or Forecast with Budget.
  Columns: MonthKey, ScenarioName ('Actual' or 'Forecast'), EntityName,
  AccountKey, AccountName, AccountGroup ('Revenue', 'Cost of Goods Sold',
  'Operating Expenses'), IsIntercompany, BudgetUSD, ResultUSD, VarianceUSD,
  FxVarianceUSD (part caused by exchange rates), OperatingVarianceUSD (the rest).
  Operating profit for a location = SUM(ResultUSD) over its accounts.

dbo.vw_ProfitDrivers: the variance grouped into business drivers.
  Columns: MonthKey, ScenarioName, EntityName, Driver, ImpactUSD.
  Drivers: 'Exchange rates', 'Milk cost', 'Overtime', 'Labor and overhead',
  'Operating expenses', 'Sales less ingredients and freight', 'Intercompany'.

dbo.vw_Consolidated: company-wide results with intercompany sales removed.
  Columns: MonthKey, ScenarioName ('Actual', 'Budget', 'Forecast'), AccountKey,
  AccountName, AccountGroup, EntityTotalUSD, EliminationUSD, ConsolidatedUSD.
  Company operating profit = SUM(ConsolidatedUSD).

dbo.FxRate: MonthKey, ScenarioKey (1 Actual, 2 Budget, 3 Forecast),
  CurrencyCode, RateToUSD (US dollars per unit of local currency).

Ignore driver amounts under $1,000; they are rounding.
"""

TOOLS = [{
    "name": "run_sql",
    "description": "Run one read-only T-SQL SELECT query against the WeilerFoods "
                   "database and return the rows as JSON. Use TOP or GROUP BY to "
                   f"keep results small; at most {MAX_ROWS} rows are returned.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "A single SELECT query"}},
        "required": ["query"],
    },
}]

BLOCKED_WORDS = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|exec|execute|"
    r"grant|revoke|deny|into|openrowset|opendatasource|openquery|bulk|backup|"
    r"restore|shutdown|use|dbcc|waitfor)\b|xp_|sp_", re.IGNORECASE)


def check_query(query):
    """Return an error message if the query isn't a single read-only SELECT."""
    cleaned = re.sub(r"--[^\n]*|/\*.*?\*/", " ", query, flags=re.DOTALL)
    cleaned = re.sub(r"'(?:[^']|'')*'", "''", cleaned)   # ignore text inside quotes
    cleaned = cleaned.strip().rstrip(";").strip()
    if ";" in cleaned:
        return "Only one statement is allowed."
    if not re.match(r"(select|with)\b", cleaned, re.IGNORECASE):
        return "Only SELECT queries are allowed."
    match = BLOCKED_WORDS.search(cleaned)
    if match:
        return f"'{match.group(0)}' is not allowed in a read-only query."
    return None


def connect():
    import pyodbc
    drivers = sorted(d for d in pyodbc.drivers()
                     if d.startswith("ODBC Driver") and d.endswith("for SQL Server"))
    if not drivers:
        sys.exit("No Microsoft ODBC Driver for SQL Server found. Install version 18.")
    return pyodbc.connect(
        f"DRIVER={{{drivers[-1]}}};SERVER=localhost;DATABASE=WeilerFoods;"
        "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;",
        autocommit=False)


def run_sql(connection, query):
    error = check_query(query)
    if error:
        return {"error": error}
    cursor = connection.cursor()
    try:
        cursor.execute(query)
        columns = [c[0] for c in cursor.description]
        rows = cursor.fetchmany(MAX_ROWS + 1)
        result = {"columns": columns,
                  "rows": [[float(v) if isinstance(v, Decimal) else v for v in r]
                           for r in rows[:MAX_ROWS]]}
        if len(rows) > MAX_ROWS:
            result["note"] = f"Only the first {MAX_ROWS} rows are shown."
        return result
    except Exception as exc:
        return {"error": str(exc)}
    finally:
        connection.rollback()   # never keep any change, even by accident


def ask(client, connection, question, history, on_query=None):
    """Answer one question. Returns (answer, list of queries run)."""
    messages = history + [{"role": "user", "content": question}]
    queries = []
    for _ in range(MAX_STEPS):
        response = client.messages.create(
            model=MODEL, max_tokens=1500, system=SYSTEM_PROMPT,
            tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            history[:] = messages[-12:] if len(messages) > 12 else messages
            return answer, queries

        results = []
        for block in response.content:
            if block.type == "tool_use":
                query = block.input.get("query", "")
                queries.append(query)
                if on_query:
                    on_query(query)
                result = run_sql(connection, query)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(result, default=str)})
        messages.append({"role": "user", "content": results})

    return "I couldn't finish that analysis in a reasonable number of steps.", queries


def main():
    from dotenv import load_dotenv
    import anthropic

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is missing. Add it to the .env file.")

    client = anthropic.Anthropic()
    connection = connect()
    history = []
    print("Weiler Foods finance agent. Ask a question, or type 'quit'.\n")
    try:
        while True:
            question = input("You: ").strip()
            if question.lower() in {"quit", "exit", "q"}:
                break
            if not question:
                continue
            answer, _ = ask(client, connection, question, history,
                            on_query=lambda q: print(f"\n[SQL]\n{q.strip()}\n"))
            print(f"Agent: {answer}\n")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
