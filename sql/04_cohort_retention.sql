-- 04 - Retention per coorte
--
-- Domanda di business: dei clienti che hanno comprato per la prima volta in
-- un certo mese, quanti comprano anche nei mesi successivi?
--
-- Coorte = i clienti con lo stesso mese di primo acquisto.
-- Parte dalla tabella `sales` di 01_clean_sales.sql e crea `cohort_retention`.

CREATE OR REPLACE TABLE cohort_retention AS

-- 1. Una riga per cliente e mese in cui ha comprato.
WITH customer_months AS (
    SELECT DISTINCT
        customer_id,
        CAST(date_trunc('month', invoice_date) AS DATE) AS activity_month
    FROM sales
),

-- 2. Accanto a ogni riga, il primo mese di quel cliente: la sua coorte.
with_cohort AS (
    SELECT
        customer_id,
        activity_month,
        min(activity_month) OVER (PARTITION BY customer_id) AS cohort_month
    FROM customer_months
),

-- 3. Clienti di ogni coorte che hanno comprato 0, 1, 2... mesi dopo.
active AS (
    SELECT
        cohort_month,
        activity_month,
        date_diff('month', cohort_month, activity_month) AS months_since_first,
        count(*)                                         AS active_customers
    FROM with_cohort
    GROUP BY cohort_month, activity_month
)

-- 4. Self-join: la tabella si unisce a sé stessa per affiancare a ogni mese
--    la dimensione della coorte, cioè i clienti attivi al mese 0.
SELECT
    a.cohort_month,
    a.activity_month,
    a.months_since_first,
    size.active_customers                            AS cohort_size,
    a.active_customers,
    100.0 * a.active_customers / size.active_customers AS retention_pct
FROM active AS a
INNER JOIN active AS size
    ON  size.cohort_month = a.cohort_month
    AND size.months_since_first = 0;

-- Riepilogo: una riga per coorte, una colonna per distanza in mesi (pivot).
-- Dicembre 2011 è escluso perché i dati si fermano al giorno 9.
-- La coorte 2009-12 non contiene solo clienti nuovi: i dati iniziano lì,
-- quindi comprende anche chi comprava già prima.
SELECT
    cohort_month,
    max(cohort_size)                                                  AS customers,
    round(max(retention_pct) FILTER (WHERE months_since_first = 1), 1)  AS m1,
    round(max(retention_pct) FILTER (WHERE months_since_first = 2), 1)  AS m2,
    round(max(retention_pct) FILTER (WHERE months_since_first = 3), 1)  AS m3,
    round(max(retention_pct) FILTER (WHERE months_since_first = 6), 1)  AS m6,
    round(max(retention_pct) FILTER (WHERE months_since_first = 9), 1)  AS m9,
    round(max(retention_pct) FILTER (WHERE months_since_first = 12), 1) AS m12
FROM cohort_retention
WHERE activity_month < DATE '2011-12-01'
GROUP BY cohort_month
ORDER BY cohort_month;
