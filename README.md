# Weiler Foods Finance Agent

An AI-assisted month-end analysis demo: a fictional food manufacturer misses
its October profit target, and an AI agent explains why, with every number
traced back to a SQL query.

Built with **SQL Server, Python, Power BI and the Claude API**.

> Weiler Foods is a fictional company and all data is invented. This is a
> personal learning project and is not affiliated with any software vendor.

![Company summary dashboard](docs/images/dashboard-summary.png)

## The story

Weiler Foods makes cheese, sauces and dough at plants in the US, Canada and
Mexico. In October 2026, operating profit came in at **$4.80M against a
$6.00M budget**. The question finance has to answer by noon: why?

| Driver | Impact |
|---|---|
| Higher milk prices (Wisconsin) | -$700K |
| Overtime after a line breakdown (Ohio) | -$350K |
| Weaker peso (Monterrey) | -$250K |
| Strong restaurant demand (Ontario) | +$100K |
| **Total** | **-$1.20M** |

## What it does

- **Consolidation:** converts four locations' results from US dollars,
  Canadian dollars and Mexican pesos, and removes intercompany sales so the
  company isn't counted as selling to itself.
- **Variance analysis:** compares actuals and forecast with budget, and
  splits each variance into the part caused by exchange rates and the part
  caused by operations.
- **Dashboard:** three Power BI pages: company summary, what drove the
  miss, and location detail by account.
- **AI agent:** answers plain-English questions. Claude writes the SQL, the
  app runs it read-only, and Claude explains the results. It never
  calculates figures itself, shows the SQL behind every answer, and declines
  questions the data can't answer.
- **Testing:** 15 automated test cases with known answers, including two
  the agent must refuse.

![What drove the miss](docs/images/dashboard-drivers.png)

![Chat screen](docs/images/chat.png)

## How it works

```
generate_data.py  ->  SQL Server (star schema)  ->  SQL views
                                                      |-> Power BI dashboard
                                                      |-> AI agent -> chat screen
```

| Layer | Files |
|---|---|
| Company design | `docs/company-design.md` |
| Database | `sql/01_create_database.sql`: star schema with entities, accounts, months, scenarios and exchange rates |
| Sample data | `python/generate_data.py`: 24 months of actuals, budget and forecast with a fixed random seed, so the demo is repeatable |
| Finance logic | `sql/02_create_views.sql`: currency conversion, eliminations, consolidation, variance and drivers |
| Dashboard | `powerbi/weiler-foods.pbix` |
| AI agent | `python/agent.py` (command line) and `python/app.py` (chat screen) |
| Tests | `python/run_tests.py`, `tests/test_cases.json`, `tests/results.md` |

### Guardrails

- The agent can run only single read-only `SELECT` statements. Anything
  else is blocked, and every query is rolled back.
- The system prompt requires every figure to come from a query, and
  forecasts to be labeled as forecasts.
- The test suite checks the database row count before and after the run.

## Test results

**15 of 15 passed**, with the database unchanged. Full answers are in
[`tests/results.md`](tests/results.md).

## Setup

Requires Windows, SQL Server 2025 Developer edition (with ODBC Driver 18),
Python 3.12 or later, Power BI Desktop and an
[Anthropic API key](https://console.anthropic.com).

1. Run `sql/01_create_database.sql` in SQL Server Management Studio.
2. Install Python packages and generate the data:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   .\.venv\Scripts\python python\generate_data.py
   ```
3. Run `sql/02_create_views.sql`.
4. Create a `.env` file in the project folder containing
   `ANTHROPIC_API_KEY=your-key`. It's excluded from Git.
5. Start the chat screen:
   ```powershell
   .\.venv\Scripts\python -m streamlit run python\app.py
   ```
6. Open `powerbi/weiler-foods.pbix` and click **Refresh**.

See [`docs/runbook.md`](docs/runbook.md) for demo prep and troubleshooting,
and [`docs/demo-script.md`](docs/demo-script.md) for the 5-minute walkthrough.

## Author

Alex Weiler
