-- Esplorazione della tabella `monthly_kpis` (creata da sql/02_monthly_kpis.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/02_monthly_kpis.sql

-- In quali 3 mesi ci sono stati più ordini?
-- Risultato: novembre 2011, novembre 2010 e ottobre 2010. Il picco è in autunno.
SELECT
    month,
    orders
FROM monthly_kpis
ORDER BY orders DESC
LIMIT 3;

-- In quali 3 mesi il fatturato è cresciuto di più rispetto all'anno prima?
-- Risultato: settembre (+17,4%), maggio (+12,6%) e agosto 2011 (+9,1%).
SELECT
    month,
    round(revenue_yoy_pct, 1) AS yoy_pct
FROM monthly_kpis
WHERE revenue_yoy_pct IS NOT NULL
ORDER BY revenue_yoy_pct DESC
LIMIT 3;
