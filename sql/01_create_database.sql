-- Weiler Foods (fictional): creates the database and tables.
-- WARNING: rerunning this erases all data in these tables.

IF DB_ID(N'WeilerFoods') IS NULL
    CREATE DATABASE WeilerFoods;
GO

USE WeilerFoods;
GO

DROP TABLE IF EXISTS dbo.FactFinancials, dbo.FxRate;
DROP TABLE IF EXISTS dbo.DimEntity, dbo.DimAccount, dbo.DimScenario, dbo.DimMonth;
GO

-- Plants and headquarters
CREATE TABLE dbo.DimEntity (
    EntityKey    int          NOT NULL PRIMARY KEY,
    EntityName   nvarchar(50) NOT NULL UNIQUE,
    EntityType   nvarchar(20) NOT NULL,
    Country      nvarchar(30) NOT NULL,
    CurrencyCode char(3)      NOT NULL
);

-- SignFactor: 1 adds to profit, -1 subtracts from it
CREATE TABLE dbo.DimAccount (
    AccountKey     int          NOT NULL PRIMARY KEY,
    AccountName    nvarchar(50) NOT NULL UNIQUE,
    AccountGroup   nvarchar(30) NOT NULL,
    SignFactor     smallint     NOT NULL CHECK (SignFactor IN (1, -1)),
    IsIntercompany bit          NOT NULL
);

CREATE TABLE dbo.DimScenario (
    ScenarioKey  int          NOT NULL PRIMARY KEY,
    ScenarioName nvarchar(20) NOT NULL UNIQUE
);

CREATE TABLE dbo.DimMonth (
    MonthKey   int          NOT NULL PRIMARY KEY,  -- 202610 = October 2026
    MonthStart date         NOT NULL UNIQUE,
    YearNum    int          NOT NULL,
    QuarterNum int          NOT NULL,
    MonthNum   int          NOT NULL,
    MonthName  nvarchar(20) NOT NULL
);

-- US dollars per one unit of local currency
CREATE TABLE dbo.FxRate (
    MonthKey     int           NOT NULL REFERENCES dbo.DimMonth (MonthKey),
    ScenarioKey  int           NOT NULL REFERENCES dbo.DimScenario (ScenarioKey),
    CurrencyCode char(3)       NOT NULL,
    RateToUSD    decimal(18,8) NOT NULL CHECK (RateToUSD > 0),
    PRIMARY KEY (MonthKey, ScenarioKey, CurrencyCode)
);

-- Financial results in local currency, stored as positive amounts
CREATE TABLE dbo.FactFinancials (
    MonthKey         int           NOT NULL REFERENCES dbo.DimMonth (MonthKey),
    ScenarioKey      int           NOT NULL REFERENCES dbo.DimScenario (ScenarioKey),
    EntityKey        int           NOT NULL REFERENCES dbo.DimEntity (EntityKey),
    AccountKey       int           NOT NULL REFERENCES dbo.DimAccount (AccountKey),
    PartnerEntityKey int           NULL REFERENCES dbo.DimEntity (EntityKey),
    AmountLocal      decimal(18,2) NOT NULL,
    PRIMARY KEY (MonthKey, ScenarioKey, EntityKey, AccountKey)
);
GO

INSERT INTO dbo.DimEntity VALUES
    (1, N'Wisconsin',  N'Plant',        N'United States', 'USD'),
    (2, N'Ohio',       N'Plant',        N'United States', 'USD'),
    (3, N'Ontario',    N'Plant',        N'Canada',        'CAD'),
    (4, N'Monterrey',  N'Plant',        N'Mexico',        'MXN'),
    (5, N'Chicago HQ', N'Headquarters', N'United States', 'USD');

INSERT INTO dbo.DimAccount VALUES
    (4000, N'Grocery Sales',            N'Revenue',             1, 0),
    (4100, N'Restaurant Sales',         N'Revenue',             1, 0),
    (4900, N'Intercompany Sales',       N'Revenue',             1, 1),
    (5000, N'Milk',                     N'Cost of Goods Sold', -1, 0),
    (5010, N'Other Ingredients',        N'Cost of Goods Sold', -1, 0),
    (5100, N'Plant Labor',              N'Cost of Goods Sold', -1, 0),
    (5110, N'Plant Overtime',           N'Cost of Goods Sold', -1, 0),
    (5200, N'Plant Overhead',           N'Cost of Goods Sold', -1, 0),
    (5300, N'Freight',                  N'Cost of Goods Sold', -1, 0),
    (5900, N'Intercompany Purchases',   N'Cost of Goods Sold', -1, 1),
    (6000, N'Selling and Marketing',    N'Operating Expenses', -1, 0),
    (6100, N'General and Administrative', N'Operating Expenses', -1, 0);

INSERT INTO dbo.DimScenario VALUES
    (1, N'Actual'), (2, N'Budget'), (3, N'Forecast');

-- 24 months: January 2025 to December 2026
INSERT INTO dbo.DimMonth
SELECT YEAR(d.MonthStart) * 100 + MONTH(d.MonthStart),
       d.MonthStart,
       YEAR(d.MonthStart),
       DATEPART(quarter, d.MonthStart),
       MONTH(d.MonthStart),
       DATENAME(month, d.MonthStart)
FROM GENERATE_SERIES(0, 23) AS s
CROSS APPLY (SELECT DATEADD(month, s.value, CAST('20250101' AS date)) AS MonthStart) AS d;
GO

-- Check the results
SELECT 'DimEntity' AS TableName, COUNT(*) AS TotalRows FROM dbo.DimEntity
UNION ALL SELECT 'DimAccount', COUNT(*) FROM dbo.DimAccount
UNION ALL SELECT 'DimScenario', COUNT(*) FROM dbo.DimScenario
UNION ALL SELECT 'DimMonth', COUNT(*) FROM dbo.DimMonth
UNION ALL SELECT 'FxRate', COUNT(*) FROM dbo.FxRate
UNION ALL SELECT 'FactFinancials', COUNT(*) FROM dbo.FactFinancials;