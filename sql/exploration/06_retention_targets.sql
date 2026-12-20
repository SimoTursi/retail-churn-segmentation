-- Esplorazione di `retention_targets` (creata da sql/06_retention_targets.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/06_retention_targets.sql

-- Con sole 2.000 sterline, quanti clienti contatto e quanto rende?
-- Risultato: i primi 50 della lista. Costano il 16% della campagna completa
-- (12.460 sterline) e danno il 38% del ritorno atteso (3.243 su 8.442).
WITH running AS (
    SELECT
        priority,
        expected_return,
        sum(cost) OVER (ORDER BY priority) AS cumulative_cost
    FROM retention_targets
    WHERE action <> 'Nessuna azione'
)
SELECT
    count(*)                    AS customers,
    max(cumulative_cost)        AS total_cost,
    round(sum(expected_return)) AS expected_return
FROM running
WHERE cumulative_cost <= 2000;

-- Da quali segmenti RFM arriva il ritorno atteso?
-- Risultato: soprattutto dai Fedeli (391 clienti, 2.957 sterline). I Dormienti
-- sono secondi con 1.758, ma 761 arrivano da un solo cliente, il 15749.
SELECT
    rfm_segment,
    count(*)                    AS customers,
    sum(cost)                   AS total_cost,
    round(sum(expected_return)) AS expected_return,
    round(max(expected_return)) AS best_customer
FROM retention_targets
WHERE action <> 'Nessuna azione'
GROUP BY rfm_segment
ORDER BY expected_return DESC;
