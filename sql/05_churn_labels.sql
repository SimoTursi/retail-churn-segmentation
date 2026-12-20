-- 05 - Etichette di churn, senza data leakage
--
-- Domanda di business: dei clienti attivi alla data di taglio, chi non ha
-- più comprato nei 150 giorni successivi?
--
-- Parte dalla tabella `sales` di 01_clean_sales.sql e crea `churn_labels`.
-- Replica churn_labels() di src/churn.py alla data di taglio del test.
--
--   <---- 365 giorni ---->|<---- 150 giorni ---->
--     chi era attivo?     |   chi ha ricomprato?
--                   13 luglio 2011        9 dicembre 2011

CREATE OR REPLACE TABLE churn_labels AS

-- 1. Le date, in un posto solo. Il taglio è l'ultimo che lascia 150 giorni
--    completi da osservare prima della fine dei dati.
--    150 = 90° percentile dei giorni tra due acquisti (148), arrotondato.
WITH data_end AS (
    SELECT CAST(max(invoice_date) AS DATE) + 1 AS end_date
    FROM sales
),

dates AS (
    SELECT
        end_date - 150       AS cutoff_date,
        end_date - 150 - 365 AS active_since,
        end_date             AS window_end
    FROM data_end
),

-- 2. PRIMA del taglio: clienti attivi nell'ultimo anno e cosa sapevamo di loro.
--    HAVING filtra i gruppi dopo GROUP BY, WHERE filtra le righe prima.
customers_before AS (
    SELECT
        s.customer_id,
        d.cutoff_date,
        date_diff('day', CAST(max(s.invoice_date) AS DATE), d.cutoff_date) AS recency,
        count(DISTINCT s.invoice)                                          AS frequency,
        sum(s.revenue)                                                     AS monetary
    FROM sales AS s
    CROSS JOIN dates AS d
    WHERE s.invoice_date < d.cutoff_date
    GROUP BY s.customer_id, d.cutoff_date, d.active_since
    HAVING max(s.invoice_date) >= d.active_since
),

-- 3. DOPO il taglio: chi ha comprato nella finestra, e quante volte.
orders_after AS (
    SELECT
        s.customer_id,
        count(DISTINCT s.invoice) AS orders
    FROM sales AS s
    CROSS JOIN dates AS d
    WHERE s.invoice_date >= d.cutoff_date
      AND s.invoice_date < d.window_end
    GROUP BY s.customer_id
)

-- 4. LEFT JOIN tiene tutti i clienti attivi, anche chi non ha più comprato:
--    per loro gli ordini sono NULL e COALESCE li trasforma in 0.
--    Gli ordini dopo il taglio servono solo a creare l'etichetta: salvarli
--    accanto alle feature sarebbe data leakage.
SELECT
    b.customer_id,
    b.cutoff_date,
    b.recency,
    b.frequency,
    b.monetary,
    CASE WHEN coalesce(a.orders, 0) = 0 THEN 1 ELSE 0 END AS churned
FROM customers_before AS b
LEFT JOIN orders_after AS a
    ON a.customer_id = b.customer_id;

-- Riepilogo: la media di una colonna di 0 e 1 è la quota di 1.
SELECT
    cutoff_date,
    count(*)                      AS customers,
    sum(churned)                  AS churned,
    round(100 * avg(churned), 1)  AS churn_rate_pct
FROM churn_labels
GROUP BY cutoff_date;
