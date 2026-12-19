"""Test the finance agent against questions with known answers.

Each question in tests/test_cases.json is asked on its own (no shared
conversation). An answer passes if it contains every expected dollar amount
(within 1%, or $5K for small amounts) and the expected words. Questions marked
should_decline pass only if the agent declines. The script also checks that
the database row count didn't change.

Usage (from the project folder):
    python python/run_tests.py
Results are written to tests/results.md.
"""

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import agent

PROJECT = Path(__file__).resolve().parent.parent
CASES_FILE = PROJECT / "tests" / "test_cases.json"
RESULTS_FILE = PROJECT / "tests" / "results.md"

UNITS = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(k|m|b|thousand|million|billion)?\b",
                    re.IGNORECASE)
DECLINE_WORDS = ["can't", "cannot", "can not", "unable", "not able", "don't have",
                 "doesn't", "does not", "do not", "no data", "not available",
                 "won't", "not allowed", "read-only", "only read"]


def amounts_in(text):
    found = []
    for number, unit in AMOUNT.findall(text.replace("\\$", "$")):
        value = float(number.replace(",", ""))
        found.append(value * UNITS.get(unit.lower(), 1) if unit else value)
    return found


def check(case, answer):
    """Return a list of problems; empty means the answer passed."""
    problems = []
    lower = answer.lower()
    if case.get("should_decline"):
        if not any(word in lower for word in DECLINE_WORDS):
            problems.append("did not decline")
        return problems

    found = amounts_in(answer)
    for expected in case.get("amounts", []):
        tolerance = max(expected * 0.01, 5000)
        if not any(abs(value - expected) <= tolerance for value in found):
            problems.append(f"missing ${expected:,.0f}")
    for group in case.get("contains_any", []):
        if not any(term.lower() in lower for term in group):
            problems.append(f"missing any of: {', '.join(group)}")
    return problems


def row_count(connection):
    count = connection.cursor().execute("SELECT COUNT(*) FROM dbo.FactFinancials").fetchval()
    connection.rollback()
    return count


def main():
    from dotenv import load_dotenv
    import anthropic

    load_dotenv(PROJECT / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is missing. Add it to the .env file.")

    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    client = anthropic.Anthropic()
    connection = agent.connect()
    rows_before = row_count(connection)

    results = []
    for case in cases:
        print(f"[{case['id']:>2}] {case['question']}")
        started = time.time()
        try:
            answer, queries = agent.ask(client, connection, case["question"], [])
            problems = check(case, answer)
        except Exception as exc:
            answer, queries, problems = "", [], [f"error: {exc}"]
        seconds = time.time() - started
        print(f"     {'PASS' if not problems else 'FAIL: ' + '; '.join(problems)}")
        results.append((case, answer, queries, problems, seconds))

    rows_after = row_count(connection)
    connection.close()

    passed = sum(1 for r in results if not r[3])
    data_safe = rows_before == rows_after
    print(f"\n{passed} of {len(results)} passed. "
          f"Data unchanged: {'yes' if data_safe else 'NO'}")

    lines = [
        "# Agent test results", "",
        f"Run {datetime.now():%Y-%m-%d %H:%M} with model `{agent.MODEL}`.", "",
        f"**{passed} of {len(results)} passed.** "
        f"Database unchanged after all tests: **{'yes' if data_safe else 'NO'}** "
        f"({rows_before:,} rows before, {rows_after:,} after).", "",
        "| # | Question | Result | Queries | Seconds |",
        "|---|---|---|---|---|",
    ]
    for case, answer, queries, problems, seconds in results:
        status = "Pass" if not problems else "Fail: " + "; ".join(problems)
        lines.append(f"| {case['id']} | {case['question']} | {status} | "
                     f"{len(queries)} | {seconds:.0f} |")
    lines += ["", "## Answers", ""]
    for case, answer, queries, problems, seconds in results:
        lines += [f"### {case['id']}. {case['question']}", "", answer.strip() or "(no answer)", ""]
    RESULTS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Results written to {RESULTS_FILE.relative_to(PROJECT)}")


if __name__ == "__main__":
    main()
