-- Weiler Foods (fictional): creates the reporting views the agent queries.
-- Run after 01_create_database.sql and python/generate_data.py.
-- Safe to rerun: CREATE OR ALTER replaces each view.
--
-- Signs: every amount is signed by its effect on profit.
-- Revenue is positive, costs are negative, and a positive variance is good.

USE WeilerFoods;
GO

-- 1. vw_FinancialsUSD
--    Every financial row, converted to US dollars at the rate for its own
--    month and scenario (actual rates for actuals, budget rates for budget).
--    SignFactor turns stored positive amounts into profit-signed amounts.
--    Every view below reads from this one.
CREATE OR ALTER VIEW dbo.vw_FinancialsUSD AS
SELECT f.MonthKey, f.ScenarioKey, s.ScenarioName,
       f.EntityKey, e.EntityName, e.CurrencyCode,
       f.AccountKey, a.AccountName, a.AccountGroup, a.IsIntercompany,
       a.SignFactor * f.AmountLocal AS ProfitLocal,
       x.RateToUSD,
       CAST(a.SignFactor * f.AmountLocal * x.RateToUSD AS decimal(18,2)) AS ProfitUSD
FROM dbo.FactFinancials AS f
JOIN dbo.DimEntity   AS e ON e.EntityKey = f.EntityKey
JOIN dbo.DimAccount  AS a ON a.AccountKey = f.AccountKey
JOIN dbo.DimScenario AS s ON s.ScenarioKey = f.ScenarioKey
JOIN dbo.FxRate      AS x ON x.MonthKey = f.MonthKey
                         AND x.ScenarioKey = f.ScenarioKey
                         AND x.CurrencyCode = e.CurrencyCode;
GO

-- 2. vw_Consolidated
--    Company-wide results: add up all locations, then remove intercompany
--    amounts so the Wisconsin-to-Monterrey cheese sale is not counted twice.
CREATE OR ALTER VIEW dbo.vw_Consolidated AS
SELECT MonthKey, ScenarioName, AccountKey, AccountName, AccountGroup,
       SUM(ProfitUSD) AS EntityTotalUSD,
       SUM(CASE WHEN IsIntercompany = 1 THEN -ProfitUSD ELSE 0 END) AS EliminationUSD,
       SUM(CASE WHEN IsIntercompany = 1 THEN 0 ELSE ProfitUSD END) AS ConsolidatedUSD
FROM dbo.vw_FinancialsUSD
GROUP BY MonthKey, ScenarioName, AccountKey, AccountName, AccountGroup;
GO

-- 3. vw_BudgetVariance
--    Actual (or forecast) compared with budget, split into the part caused by
--    exchange rates and everything else.
--      FxVarianceUSD        = result at actual rates - result at budget rates
--      OperatingVarianceUSD = result at budget rates - budget
--    Intercompany cheese is priced in US dollars, so it has no exchange rate effect.
CREATE OR ALTER VIEW dbo.vw_BudgetVariance AS
SELECT c.MonthKey, c.ScenarioName, c.EntityName, c.AccountKey, c.AccountName,
       c.AccountGroup, c.IsIntercompany,
       b.ProfitUSD AS BudgetUSD,
       c.ProfitUSD AS ResultUSD,
       c.ProfitUSD - b.ProfitUSD AS VarianceUSD,
       CASE WHEN c.IsIntercompany = 1 THEN 0
            ELSE c.ProfitUSD - CAST(c.ProfitLocal * b.RateToUSD AS decimal(18,2))
       END AS FxVarianceUSD,
       CASE WHEN c.IsIntercompany = 1 THEN c.ProfitUSD - b.ProfitUSD
            ELSE CAST(c.ProfitLocal * b.RateToUSD AS decimal(18,2)) - b.ProfitUSD
       END AS OperatingVarianceUSD
FROM dbo.vw_FinancialsUSD AS c
JOIN dbo.vw_FinancialsUSD AS b ON b.MonthKey = c.MonthKey
                              AND b.EntityKey = c.EntityKey
                              AND b.AccountKey = c.AccountKey
                              AND b.ScenarioName = N'Budget'
WHERE c.ScenarioName IN (N'Actual', N'Forecast');
GO

-- 4. vw_ProfitDrivers
--    Why profit differed from budget, grouped into business drivers.
CREATE OR ALTER VIEW dbo.vw_ProfitDrivers AS
WITH Drivers AS (
    SELECT MonthKey, ScenarioName, EntityName,
           N'Exchange rates' AS Driver, FxVarianceUSD AS ImpactUSD
    FROM dbo.vw_BudgetVariance
    UNION ALL
    SELECT MonthKey, ScenarioName, EntityName,
           CASE WHEN IsIntercompany = 1 THEN N'Intercompany'
                WHEN AccountName = N'Milk' THEN N'Milk cost'
                WHEN AccountName = N'Plant Overtime' THEN N'Overtime'
                WHEN AccountName IN (N'Plant Labor', N'Plant Overhead') THEN N'Labor and overhead'
                WHEN AccountGroup = N'Operating Expenses' THEN N'Operating expenses'
                ELSE N'Sales less ingredients and freight' END,
           OperatingVarianceUSD
    FROM dbo.vw_BudgetVariance
)
SELECT MonthKey, ScenarioName, EntityName, Driver, SUM(ImpactUSD) AS ImpactUSD
FROM Drivers
GROUP BY MonthKey, ScenarioName, EntityName, Driver;
GO
