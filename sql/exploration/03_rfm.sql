-- Esplorazione della tabella `customer_rfm` (creata da sql/03_rfm.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/03_rfm.sql

-- NTILE va bene per i punteggi? Controllo sui clienti con un solo ordine.
-- Risultato: no. 1.168 clienti ricevono 1 e altri 445, identici, ricevono 2.
-- Per questo sql/03_rfm.sql usa la posizione media dei pari merito.
WITH quintiles AS (
    SELECT
        frequency,
        ntile(5) OVER (ORDER BY frequency) AS ntile_score
    FROM customer_rfm
)
SELECT
    ntile_score,
    count(*) AS customers
FROM quintiles
WHERE frequency = 1
GROUP BY ntile_score
ORDER BY ntile_score;

-- Quali sono i 10 clienti "A rischio" che hanno speso di più?
-- Risultato: il primo è il 13902 (30.392 sterline), ma non compra da 633
-- giorni. La spesa passata da sola non basta per scegliere chi contattare.
SELECT
    customer_id,
    recency,
    round(monetary, 2) AS monetary
FROM customer_rfm
WHERE rfm_segment = 'A rischio'
ORDER BY monetary DESC
LIMIT 10;
