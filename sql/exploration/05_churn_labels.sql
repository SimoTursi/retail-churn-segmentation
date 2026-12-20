-- Esplorazione della tabella `churn_labels` (creata da sql/05_churn_labels.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/05_churn_labels.sql

-- Chi non compra da più tempo abbandona di più?
-- Risultato: sì. Il churn passa dal 20,1% (ultimo acquisto entro 30 giorni)
-- al 65,9% (oltre 180 giorni).
SELECT
    CASE
        WHEN recency <= 30 THEN '1. fino a 30 giorni'
        WHEN recency <= 90 THEN '2. 31-90 giorni'
        WHEN recency <= 180 THEN '3. 91-180 giorni'
        ELSE '4. oltre 180 giorni'
    END                          AS recency_band,
    count(*)                     AS customers,
    round(100 * avg(churned), 1) AS churn_rate_pct
FROM churn_labels
GROUP BY recency_band
ORDER BY recency_band;

-- E chi ha fatto più ordini resta di più?
-- Risultato: sì. Il churn è del 69,9% con un solo ordine e del 17,1% con più
-- di 5. È un'associazione: non dimostra che un ordine in più riduca il churn.
SELECT
    CASE
        WHEN frequency = 1 THEN '1. un ordine'
        WHEN frequency = 2 THEN '2. due ordini'
        WHEN frequency <= 5 THEN '3. 3-5 ordini'
        ELSE '4. più di 5 ordini'
    END                          AS frequency_band,
    count(*)                     AS customers,
    round(100 * avg(churned), 1) AS churn_rate_pct
FROM churn_labels
GROUP BY frequency_band
ORDER BY frequency_band;
