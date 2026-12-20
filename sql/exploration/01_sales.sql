-- Esplorazione della tabella `sales` (creata da sql/01_clean_sales.sql).
-- duckdb -readonly data/interim/retail.duckdb -f sql/exploration/01_sales.sql

-- Quali sono i 5 paesi con più fatturato nel 2011?
-- Risultato: il Regno Unito fa 6,35 milioni di sterline, l'82% del totale.
SELECT
    country,
    round(sum(revenue)) AS revenue
FROM sales
WHERE invoice_date >= '2011-01-01'
GROUP BY country
ORDER BY revenue DESC
LIMIT 5;

-- Chi sono i 5 clienti con più fatturato, e con quanti ordini?
-- Risultato: il primo è il 18102 (579.129 sterline, 145 ordini). In cinque
-- fanno l'11,5% del fatturato.
SELECT
    customer_id,
    count(DISTINCT invoice) AS orders,
    round(sum(revenue))     AS revenue
FROM sales
GROUP BY customer_id
ORDER BY revenue DESC
LIMIT 5;
