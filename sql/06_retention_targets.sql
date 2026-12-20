-- 06 - Chi contattare, e con quale offerta
--
-- Domanda di business: a quali clienti conviene mandare un'offerta, e in
-- quale ordine di priorità?
--
-- valore atteso = P(churn) x CLV x margine x tasso di recupero - costo
--
-- P(churn) e CLV arrivano dai modelli Python (reports/retention_targets.csv,
-- creato da `make targets`). La decisione, invece, è ricalcolata qui da zero,
-- come in assign_actions() di src/targeting.py.
-- Usa anche `customer_rfm` di 03_rfm.sql e crea `retention_targets`.

CREATE OR REPLACE TABLE retention_targets AS

-- 1. Ipotesi, non dati: margine 30% e un churner su cinque recuperato.
WITH assumptions AS (
    SELECT
        0.30 AS margin,
        0.20 AS recovery_rate
),

-- 2. Le offerte possibili. "Nessuna azione" costa 0 e rende 0: vince quando
--    le altre due sono in perdita. VALUES crea una piccola tabella a mano.
offers AS (
    SELECT *
    FROM (
        VALUES
            ('Offerta forte', 40, 1.0),
            ('Offerta leggera', 10, 0.5),
            ('Nessuna azione', 0, 0.0)
    ) AS t (action, cost, recovery_share)
),

-- 3. Risultati dei modelli per i clienti attivi.
scored AS (
    SELECT
        customer_id,
        churn_probability,
        clv_12m
    FROM read_csv('reports/retention_targets.csv', header = true)
),

-- 4. CROSS JOIN: ogni cliente con ogni offerta, quindi tre righe per cliente.
customer_offers AS (
    SELECT
        s.customer_id,
        s.churn_probability,
        s.clv_12m,
        o.action,
        o.cost,
        s.churn_probability * s.clv_12m * a.margin
            * a.recovery_rate * o.recovery_share - o.cost AS expected_return
    FROM scored AS s
    CROSS JOIN offers AS o
    CROSS JOIN assumptions AS a
),

-- 5. Per ogni cliente resta solo l'opzione migliore. QUALIFY filtra sul
--    risultato di una funzione finestra, come HAVING fa con GROUP BY.
--    A parità di valore vince "Nessuna azione", poi l'offerta forte.
best_option AS (
    SELECT *
    FROM customer_offers
    QUALIFY row_number() OVER (
        PARTITION BY customer_id
        ORDER BY expected_return DESC, (cost = 0) DESC, cost DESC
    ) = 1
)

-- 6. Aggiunge il profilo RFM e la priorità di contatto.
SELECT
    row_number() OVER (
        ORDER BY b.expected_return DESC, b.customer_id
    ) AS priority,
    b.customer_id,
    r.rfm_segment,
    r.recency,
    r.monetary,
    b.churn_probability,
    b.clv_12m,
    b.action,
    b.cost,
    b.expected_return
FROM best_option AS b
INNER JOIN customer_rfm AS r
    ON r.customer_id = b.customer_id;

-- Riepilogo della campagna.
SELECT
    action,
    count(*)                       AS customers,
    sum(cost)                      AS total_cost,
    round(sum(expected_return), 2) AS expected_return
FROM retention_targets
GROUP BY action
ORDER BY expected_return DESC;
