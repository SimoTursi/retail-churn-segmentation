-- 02 - KPI mensili
--
-- Domanda di business: come vanno fatturato, ordini e clienti attivi ogni
-- mese, rispetto al mese prima e allo stesso mese dell'anno prima?
--
-- Parte dalla tabella `sales` di 01_clean_sales.sql e crea `monthly_kpis`.

CREATE OR REPLACE TABLE monthly_kpis AS

-- 1. Una riga per mese. Una fattura occupa più righe, quindi ordini e clienti
--    si contano con DISTINCT.
WITH monthly AS (
    SELECT
        CAST(date_trunc('month', invoice_date) AS DATE) AS month,
        sum(revenue)                                    AS revenue,
        count(DISTINCT invoice)                         AS orders,
        count(DISTINCT customer_id)                     AS active_customers,
        CAST(max(invoice_date) AS DATE)                 AS last_sale_date
    FROM sales
    GROUP BY 1  -- 1 = la prima colonna del SELECT, cioè il mese
),

-- 2. LAG prende il valore di una riga precedente: 1 riga fa = mese prima,
--    12 righe fa = anno prima. Funziona perché non manca nessun mese.
with_previous AS (
    SELECT
        *,
        lag(revenue, 1)  OVER (ORDER BY month) AS revenue_prev_month,
        lag(revenue, 12) OVER (ORDER BY month) AS revenue_prev_year
    FROM monthly
)

-- 3. Variazioni percentuali. Dove manca il confronto il risultato è NULL.
SELECT
    month,
    revenue,
    orders,
    active_customers,
    revenue / orders                              AS avg_order_value,
    100 * (revenue / revenue_prev_month - 1)      AS revenue_mom_pct,
    100 * (revenue / revenue_prev_year - 1)       AS revenue_yoy_pct,
    last_sale_date
FROM with_previous;

-- Riepilogo. Dicembre 2011 si ferma al giorno 9: le sue variazioni non sono
-- confrontabili con quelle degli altri mesi.
SELECT
    month,
    round(revenue)            AS revenue,
    orders,
    active_customers,
    round(avg_order_value, 2) AS avg_order_value,
    round(revenue_mom_pct, 1) AS mom_pct,
    round(revenue_yoy_pct, 1) AS yoy_pct,
    last_sale_date
FROM monthly_kpis
ORDER BY month;
