-- 03 - RFM: punteggi e segmenti dei clienti
--
-- Domanda di business: chi sono i clienti migliori, chi sta smettendo di
-- comprare e quanto pesa ogni gruppo sul fatturato?
--
-- Parte dalla tabella `sales` di 01_clean_sales.sql e crea `customer_rfm`.
-- Replica compute_rfm(), rfm_scores() e rfm_segment() di src/features.py.

CREATE OR REPLACE TABLE customer_rfm AS

-- 1. Data di riferimento: il giorno dopo l'ultima vendita (10 dicembre 2011).
WITH reference AS (
    SELECT CAST(max(invoice_date) AS DATE) + 1 AS snapshot_date
    FROM sales
),

-- 2. Una riga per cliente: giorni dall'ultimo acquisto, ordini, spesa totale
--    e giorni dal primo acquisto.
rfm AS (
    SELECT
        s.customer_id,
        date_diff('day', CAST(max(s.invoice_date) AS DATE), r.snapshot_date) AS recency,
        count(DISTINCT s.invoice)                                            AS frequency,
        sum(s.revenue)                                                       AS monetary,
        date_diff('day', CAST(min(s.invoice_date) AS DATE), r.snapshot_date) AS tenure
    FROM sales AS s
    CROSS JOIN reference AS r
    GROUP BY s.customer_id, r.snapshot_date
),

-- 3. Posizione di ogni cliente in classifica, da 0 a 1. Chi ha lo stesso
--    valore ha la stessa posizione (la media del gruppo).
--    NTILE(5) sarebbe più corto, ma divide a caso i pareggi: clienti con un
--    solo ordine finirebbero in parte con punteggio 1 e in parte con 2.
positions AS (
    SELECT
        *,
        (rank() OVER (ORDER BY recency)
            + (count(*) OVER (PARTITION BY recency) - 1) / 2.0)
            / count(*) OVER ()   AS recency_position,
        (rank() OVER (ORDER BY frequency)
            + (count(*) OVER (PARTITION BY frequency) - 1) / 2.0)
            / count(*) OVER ()   AS frequency_position,
        (rank() OVER (ORDER BY monetary)
            + (count(*) OVER (PARTITION BY monetary) - 1) / 2.0)
            / count(*) OVER ()   AS monetary_position
    FROM rfm
),

-- 4. Punteggi da 1 a 5, dove 5 è il migliore. La recency è al contrario:
--    meno giorni sono passati, più alto è il punteggio.
scores AS (
    SELECT
        customer_id,
        recency,
        frequency,
        monetary,
        tenure,
        CAST(6 - ceil(recency_position * 5) AS INTEGER) AS r_score,
        CAST(ceil(frequency_position * 5) AS INTEGER)   AS f_score,
        CAST(ceil(monetary_position * 5) AS INTEGER)    AS m_score
    FROM positions
)

-- 5. Nome del segmento. CASE si ferma alla prima condizione vera.
SELECT
    *,
    CASE
        WHEN r_score <= 2 AND f_score <= 2 THEN 'Dormienti'
        WHEN r_score <= 2 AND f_score <= 4 THEN 'A rischio'
        WHEN r_score <= 2                  THEN 'Da non perdere'
        WHEN r_score = 3 AND f_score <= 2  THEN 'In assopimento'
        WHEN r_score = 3 AND f_score = 3   THEN 'Da seguire'
        WHEN r_score = 3                   THEN 'Fedeli'
        WHEN r_score = 5 AND f_score = 1   THEN 'Nuovi'
        WHEN f_score = 1                   THEN 'Promettenti'
        WHEN f_score <= 3                  THEN 'Potenziali fedeli'
        WHEN r_score = 5                   THEN 'Campioni'
        ELSE 'Fedeli'
    END AS rfm_segment
FROM scores;

-- Riepilogo: quanti clienti e quanto fatturato in ogni segmento.
SELECT
    rfm_segment,
    count(*)                                                 AS customers,
    round(100.0 * count(*) / sum(count(*)) OVER (), 1)       AS customers_pct,
    round(100 * sum(monetary) / sum(sum(monetary)) OVER (), 1) AS revenue_pct,
    round(avg(recency))                                      AS avg_recency,
    round(avg(frequency), 1)                                 AS avg_orders,
    round(avg(monetary))                                     AS avg_spend
FROM customer_rfm
GROUP BY rfm_segment
ORDER BY revenue_pct DESC;
