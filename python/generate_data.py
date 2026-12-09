"""Generate fictional financial data for Weiler Foods and load it into SQL Server.

Usage:
    python generate_data.py              write CSV files and load SQL Server
    python generate_data.py --csv-only   write CSV files only

Rerunning replaces all rows in FactFinancials and FxRate. The random seed is
fixed, so every run produces the same numbers.
"""

import csv
import random
import sys
from pathlib import Path

DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"

ACTUAL, BUDGET, FORECAST = 1, 2, 3
WISCONSIN, OHIO, ONTARIO, MONTERREY, HQ = 1, 2, 3, 4, 5
CURRENCY = {WISCONSIN: "USD", OHIO: "USD", ONTARIO: "CAD", MONTERREY: "MXN", HQ: "USD"}

GROCERY, RESTAURANT, IC_SALES = 4000, 4100, 4900
MILK, INGREDIENTS, LABOR, OVERTIME, OVERHEAD, FREIGHT = 5000, 5010, 5100, 5110, 5200, 5300
IC_PURCHASES, SELLING, ADMIN = 5900, 6000, 6100

REVENUE = {GROCERY, RESTAURANT, IC_SALES}
# These move with sales volume. Everything else is treated as a fixed cost.
VOLUME_BASED = {GROCERY, RESTAURANT, IC_SALES, MILK, INGREDIENTS, FREIGHT}

MONTHS = [year * 100 + month for year in (2025, 2026) for month in range(1, 13)]
OCTOBER = 202610

# October 2026 budget in thousands of US dollars. Other months scale from this.
# Operating profit: 3,100 + 2,800 + 1,600 + 1,000 - 2,500 = 6,000
BASE = {
    WISCONSIN: {GROCERY: 14000, RESTAURANT: 8000, IC_SALES: 2000, MILK: 11500,
                INGREDIENTS: 1500, LABOR: 2800, OVERTIME: 150, OVERHEAD: 2400,
                FREIGHT: 1200, SELLING: 900, ADMIN: 450},
    OHIO: {GROCERY: 9000, RESTAURANT: 7000, INGREDIENTS: 6800, LABOR: 2600,
           OVERTIME: 150, OVERHEAD: 1700, FREIGHT: 900, SELLING: 700, ADMIN: 350},
    ONTARIO: {GROCERY: 5000, RESTAURANT: 6000, INGREDIENTS: 4900, LABOR: 1800,
              OVERTIME: 80, OVERHEAD: 1200, FREIGHT: 620, SELLING: 500, ADMIN: 300},
    # Monterrey's intercompany purchases are added in build_entities()
    MONTERREY: {GROCERY: 5000, RESTAURANT: 6000, INGREDIENTS: 3600, LABOR: 1700,
                OVERTIME: 100, OVERHEAD: 1100, FREIGHT: 700, SELLING: 500, ADMIN: 300},
    HQ: {ADMIN: 2500},
}

# Sales pattern by calendar month, with October = 1.00
SEASON = {1: .95, 2: .94, 3: .97, 4: .97, 5: .98, 6: .98,
          7: .97, 8: .99, 9: 1.00, 10: 1.00, 11: 1.06, 12: 1.08}

# US dollars per unit of local currency (invented)
BASE_FX = {"USD": 1.0, "CAD": 0.73, "MXN": 0.056}
BUDGET_FX = {2025: {"USD": 1.0, "CAD": 0.72, "MXN": 0.055}, 2026: BASE_FX}

# ---- The planted story ----
# The peso falls one-twelfth (8.3%) below budget by October.
PESO_VS_BUDGET = {202608: 0.99, 202609: 0.97, 202610: 11 / 12, 202611: 0.92, 202612: 0.93}
# Milk climbs. October is exactly $700K over budget.
MILK_VS_BUDGET = {202608: 1.015, 202609: 1.03, 202610: 12200 / 11500,
                  202611: 1.05, 202612: 1.04}
# October drivers in thousands of US dollars (Ontario converts to CAD below)
OCTOBER_CHANGES = {
    OHIO: {OVERTIME: 350},                                       # line breakdown
    ONTARIO: {RESTAURANT: 250, INGREDIENTS: 130, FREIGHT: 20},   # +100 profit
}
# Small October shifts that cancel out, so the data isn't suspiciously perfect
OCTOBER_OFFSETS = {
    WISCONSIN: {GROCERY: -38, RESTAURANT: 38, LABOR: 21, OVERHEAD: -21},
    OHIO: {GROCERY: 27, RESTAURANT: -27, LABOR: -14, OVERHEAD: 14},
    ONTARIO: {LABOR: 9, OVERHEAD: -9},
    MONTERREY: {GROCERY: -16, RESTAURANT: 16, SELLING: 8, ADMIN: -8},
}


def fx_rate(rng, month, scenario, currency):
    budget = BUDGET_FX[month // 100][currency]
    if currency == "USD" or scenario == BUDGET:
        return budget
    if currency == "MXN" and month in PESO_VS_BUDGET:
        return round(budget * PESO_VS_BUDGET[month], 8)
    if month >= OCTOBER:
        return budget
    return round(budget * rng.uniform(0.99, 1.01), 8)


def build_entities(rng, month, scenario, rates):
    """Return {entity: {account: local currency amount}} for one month."""
    months_from_base = MONTHS.index(month) - MONTHS.index(OCTOBER)
    volume = SEASON[month % 100] * 1.003 ** months_from_base
    fixed = 1.002 ** months_from_base
    noisy = scenario == ACTUAL and month != OCTOBER

    results = {}
    for entity, accounts in BASE.items():
        entity_noise = rng.gauss(1, 0.004) if noisy else 1
        amounts = {}
        for account, thousands in accounts.items():
            usd = thousands * 1000
            if account in VOLUME_BASED:
                usd *= volume * entity_noise
            else:
                usd *= fixed
            if noisy:
                usd *= rng.gauss(1, 0.004)
            if scenario != BUDGET and account == MILK:
                usd *= MILK_VS_BUDGET.get(month, 1)
            if scenario == ACTUAL and month == OCTOBER:
                usd += OCTOBER_CHANGES.get(entity, {}).get(account, 0) * 1000
                usd += OCTOBER_OFFSETS.get(entity, {}).get(account, 0) * 1000
            if scenario == FORECAST and entity == OHIO and account == OVERTIME:
                usd += 150_000 if month == 202611 else 0   # repairs finishing
            # Local prices don't change when exchange rates do, so local
            # amounts are always set at the fixed base rate.
            amounts[account] = round(usd / BASE_FX[CURRENCY[entity]], 2)
        results[entity] = amounts

    # Monterrey buys cheese in dollars, so a weaker peso means it pays more pesos.
    cheese_usd = results[WISCONSIN][IC_SALES]
    results[MONTERREY][IC_PURCHASES] = round(cheese_usd / rates["MXN"], 2)
    return results


def generate():
    rng = random.Random(2026)
    facts, fx = [], []
    periods = ([(m, BUDGET) for m in MONTHS]
               + [(m, ACTUAL) for m in MONTHS if m <= OCTOBER]
               + [(m, FORECAST) for m in MONTHS if m > OCTOBER])
    for month, scenario in periods:
        rates = {c: fx_rate(rng, month, scenario, c) for c in BASE_FX}
        fx += [(month, scenario, c, f"{r:.8f}") for c, r in rates.items()]
        for entity, accounts in build_entities(rng, month, scenario, rates).items():
            for account, amount in accounts.items():
                partner = {IC_SALES: MONTERREY, IC_PURCHASES: WISCONSIN}.get(account)
                facts.append((month, scenario, entity, account, partner, f"{amount:.2f}"))
    return facts, fx


def profit_usd(facts, fx, month, scenario):
    """Operating profit in US dollars by entity."""
    rates = {(m, s, c): float(r) for m, s, c, r in fx}
    totals = {}
    for m, s, entity, account, _, amount in facts:
        if (m, s) == (month, scenario):
            sign = 1 if account in REVENUE else -1
            usd = sign * float(amount) * rates[m, s, CURRENCY[entity]]
            totals[entity] = totals.get(entity, 0) + usd
    return totals


def write_csv(name, header, rows):
    DATA_FOLDER.mkdir(exist_ok=True)
    with open(DATA_FOLDER / name, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def load_sql_server(facts, fx):
    import pyodbc

    drivers = sorted(d for d in pyodbc.drivers()
                     if d.startswith("ODBC Driver") and d.endswith("for SQL Server"))
    if not drivers:
        sys.exit("No Microsoft ODBC Driver for SQL Server found. Install version 18.")

    connection = pyodbc.connect(
        f"DRIVER={{{drivers[-1]}}};SERVER=localhost;DATABASE=WeilerFoods;"
        "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;")
    try:
        cursor = connection.cursor()
        # One transaction: if anything fails, the old data stays in place.
        cursor.execute("DELETE FROM dbo.FactFinancials")
        cursor.execute("DELETE FROM dbo.FxRate")
        cursor.executemany(
            "INSERT INTO dbo.FxRate (MonthKey, ScenarioKey, CurrencyCode, RateToUSD) "
            "VALUES (?, ?, ?, CAST(? AS decimal(18,8)))", fx)
        cursor.executemany(
            "INSERT INTO dbo.FactFinancials (MonthKey, ScenarioKey, EntityKey, "
            "AccountKey, PartnerEntityKey, AmountLocal) "
            "VALUES (?, ?, ?, ?, ?, CAST(? AS decimal(18,2)))", facts)
        connection.commit()
        fact_count = cursor.execute("SELECT COUNT(*) FROM dbo.FactFinancials").fetchval()
        fx_count = cursor.execute("SELECT COUNT(*) FROM dbo.FxRate").fetchval()
    finally:
        connection.close()
    print(f"Loaded SQL Server: {fact_count:,} financial rows, {fx_count} exchange rates")


def main():
    facts, fx = generate()
    write_csv("financials.csv", ["MonthKey", "ScenarioKey", "EntityKey", "AccountKey",
                                 "PartnerEntityKey", "AmountLocal"], facts)
    write_csv("fx_rates.csv", ["MonthKey", "ScenarioKey", "CurrencyCode", "RateToUSD"], fx)
    print(f"Wrote CSV files: {len(facts):,} financial rows, {len(fx)} exchange rates")

    if "--csv-only" not in sys.argv:
        load_sql_server(facts, fx)

    budget = profit_usd(facts, fx, OCTOBER, BUDGET)
    actual = profit_usd(facts, fx, OCTOBER, ACTUAL)
    names = {WISCONSIN: "Wisconsin", OHIO: "Ohio", ONTARIO: "Ontario",
             MONTERREY: "Monterrey", HQ: "Chicago HQ"}
    print("\nOctober 2026 operating profit ($M)")
    print(f"{'':12}{'Budget':>8}{'Actual':>8}{'Change':>8}")
    rows = [(names[e], budget[e], actual[e]) for e in names]
    rows.append(("Total", sum(budget.values()), sum(actual.values())))
    for name, b, a in rows:
        print(f"{name:12}{b / 1e6:8.2f}{a / 1e6:8.2f}{(a - b) / 1e6:+8.2f}")


if __name__ == "__main__":
    main()
