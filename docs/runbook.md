# Runbook

All commands run in PowerShell from the project folder:

```powershell
cd $HOME\finance-variance-agent
```

## Before a demo (10 minutes)

1. **Check SQL Server is running:**
   ```powershell
   Get-Service MSSQLSERVER
   ```
   Status should be **Running**. If not, see Troubleshooting.
2. **Reset the data** (optional, if anything was changed):
   ```powershell
   .\.venv\Scripts\python python\generate_data.py
   ```
   The final table should show October operating profit of $6.00M budget
   and $4.80M actual.
3. **Refresh Power BI:** open `powerbi\weiler-foods.pbix`, click
   **Refresh**, and set the Month to **Oct 2026** on the Company Summary
   page.
4. **Start the chat screen:**
   ```powershell
   .\.venv\Scripts\python -m streamlit run python\app.py
   ```
   Click **Start over**, then ask one practice question so the first
   answer in the demo isn't slow.
5. **Close everything else:** email, chat apps and notifications.
6. **Have the backup ready:** the recorded demo video, in case anything
   fails live.

## After a demo

Press **Ctrl+C** in PowerShell to stop the chat screen.

## Rerun the tests

```powershell
.\.venv\Scripts\python python\run_tests.py
```

Results are saved to `tests\results.md`. Each run costs well under a dollar
in API usage.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Get-Service` shows **Stopped** | Open PowerShell **as administrator** and run `Start-Service MSSQLSERVER` |
| "No Microsoft ODBC Driver for SQL Server found" | Install Microsoft ODBC Driver 18 for SQL Server |
| "ANTHROPIC_API_KEY is missing" | Check that `.env` exists in the project folder and contains `ANTHROPIC_API_KEY=...` |
| API error about credits or authentication | Check the balance and key at console.anthropic.com |
| Chat screen says port 8501 is in use | A previous copy is still running. Close its PowerShell window, or open `http://localhost:8501` |
| Power BI shows old numbers | Click **Refresh** on the Home tab |
| Power BI can't connect | Confirm SQL Server is running, then check the server is `localhost` and the database is `WeilerFoods` |
| Agent gives a wrong number | Open "SQL behind this answer", rerun the query in SSMS, and log a GitHub issue with the question, expected answer and actual answer |
