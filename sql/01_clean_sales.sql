-- 01 - Vendite pulite dal CSV grezzo
--
-- Domanda di business: quali righe sono vendite vere, di prodotti veri,
-- a clienti che sappiamo identificare?
--
-- Replica clean_transactions() di src/data.py. Crea la tabella `sales`,
-- su cui si basano tutte le query successive.
-- Dialetto: DuckDB. Da eseguire dalla cartella principale del repo.

CREATE OR REPLACE TABLE sales AS

-- 1. Legge il CSV, dà nomi semplici alle colonne ed elimina le righe duplicate.
WITH transactions AS (
    SELECT DISTINCT
        Invoice                       AS invoice,
        StockCode                     AS stock_code,
        Description                   AS description,
        Quantity                      AS quantity,
        InvoiceDate                   AS invoice_date,
        Price                         AS price,
        CAST("Customer ID" AS BIGINT) AS customer_id,
        Country                       AS country
    FROM read_csv(
        'data/raw/online_retail_II.csv',
        header = true,
        columns = {
            'Invoice': 'VARCHAR',
            'StockCode': 'VARCHAR',
            'Description': 'VARCHAR',
            'Quantity': 'BIGINT',
            'InvoiceDate': 'TIMESTAMP',
            'Price': 'DOUBLE',
            'Customer ID': 'DOUBLE',
            'Country': 'VARCHAR'
        }
    )
),

-- 2. Etichetta ogni riga in base al numero di fattura e tiene solo i prodotti
--    venduti a clienti con ID. POST, M, ecc. sono spedizioni, sconti, rettifiche.
product_rows AS (
    SELECT
        *,
        CASE
            WHEN invoice LIKE 'C%' THEN 'return'
            WHEN invoice LIKE 'A%' THEN 'bad_debt'
            ELSE 'sale'
        END AS row_type
    FROM transactions
    WHERE customer_id IS NOT NULL
      AND upper(trim(stock_code)) NOT IN (
          'POST', 'DOT', 'C2', 'C3', 'M', 'D', 'S', 'B', 'BANK CHARGES',
          'AMAZONFEE', 'ADJUST', 'ADJUST2', 'GIFT', 'TEST001', 'TEST002'
      )
      -- In LIKE il simbolo _ vale "un carattere qualsiasi": qui serve un _ vero.
      AND NOT starts_with(upper(trim(stock_code)), 'GIFT_')
),

-- 3. Vendite valide, ognuna con un numero che la identifica.
--    MATERIALIZED: calcolata una volta sola, così i numeri restano gli stessi.
valid_sales AS MATERIALIZED (
    SELECT
        row_number() OVER () AS sale_id,
        *
    FROM product_rows
    WHERE row_type = 'sale'
      AND quantity > 0
      AND price > 0
),

-- 4. Resi, anch'essi numerati. La quantità è negativa: cambia segno per
--    poterla confrontare con quella della vendita.
customer_returns AS MATERIALIZED (
    SELECT
        row_number() OVER () AS return_id,
        customer_id,
        stock_code,
        -quantity            AS quantity,
        invoice_date
    FROM product_rows
    WHERE row_type = 'return'
),

-- 5. Per ogni reso, le vendite precedenti con stesso cliente, prodotto e
--    quantità, numerate dalla più recente (1) alla più vecchia.
matches AS (
    SELECT
        s.sale_id,
        row_number() OVER (
            PARTITION BY r.return_id
            ORDER BY s.invoice_date DESC, s.sale_id
        ) AS recency_rank
    FROM customer_returns AS r
    INNER JOIN valid_sales AS s
        ON  s.customer_id = r.customer_id
        AND s.stock_code = r.stock_code
        AND s.quantity = r.quantity
        AND s.invoice_date <= r.invoice_date
)

-- 6. Anti-join: tiene le vendite che nessun reso ha annullato.
SELECT
    s.invoice,
    s.stock_code,
    s.description,
    s.quantity,
    s.invoice_date,
    s.price,
    s.customer_id,
    s.country,
    s.quantity * s.price AS revenue
FROM valid_sales AS s
WHERE NOT EXISTS (
    SELECT 1
    FROM matches AS m
    WHERE m.sale_id = s.sale_id
      AND m.recency_rank = 1
);

-- Riepilogo: deve dare gli stessi numeri di `make data`.
SELECT
    count(*)                    AS sales_rows,
    count(DISTINCT customer_id) AS customers,
    round(sum(revenue), 2)      AS revenue,
    min(invoice_date)           AS first_sale,
    max(invoice_date)           AS last_sale
FROM sales;
