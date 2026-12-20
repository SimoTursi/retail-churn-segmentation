-- Esplorazione di `cohort_retention` (creata da sql/04_cohort_retention.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/04_cohort_retention.sql

-- Come si comporta nel tempo la coorte di novembre 2010?
-- Risultato: scende al 9,5% dopo 2 mesi e risale al 25,1% dopo 12, cioè nel
-- novembre successivo. Il mese 13 è dicembre 2011, incompleto.
SELECT
    months_since_first,
    active_customers,
    round(retention_pct, 1) AS retention_pct
FROM cohort_retention
WHERE cohort_month = '2010-11-01'
ORDER BY months_since_first;

-- Quanti clienti nuovi comprano dopo 1, 6 e 12 mesi, sommando le coorti?
-- Esclude la coorte 2009-12 (comprende clienti già esistenti) e il mese di
-- dicembre 2011 (incompleto).
-- Risultato: 20,9% dopo 1 mese, 18,4% dopo 6 e 18,4% dopo 12.
SELECT
    months_since_first,
    sum(cohort_size)      AS customers,
    sum(active_customers) AS active_customers,
    round(100.0 * sum(active_customers) / sum(cohort_size), 1) AS retention_pct
FROM cohort_retention
WHERE cohort_month > '2009-12-01'
  AND activity_month < '2011-12-01'
  AND months_since_first IN (1, 6, 12)
GROUP BY months_since_first
ORDER BY months_since_first;
