"""Esegue le query di sql/ con DuckDB, in ordine di nome.

Uso, dalla cartella principale del repo:
    python -m src.sql_runner        # tutte le query
    python -m src.sql_runner 01     # solo i file che iniziano con 01

Le tabelle create restano in data/interim/retail.duckdb. Di ogni file si
stampa il risultato dell'ultima istruzione.
"""

import sys
from pathlib import Path

import duckdb
import pandas as pd

from src.data import INTERIM_DIR, PROJECT_ROOT

SQL_DIR = PROJECT_ROOT / "sql"
DB_PATH = INTERIM_DIR / "retail.duckdb"


def run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> pd.DataFrame:
    """Esegue tutte le istruzioni del file e restituisce il risultato dell'ultima."""
    return con.execute(path.read_text(encoding="utf-8")).df()


def main() -> None:
    prefix = sys.argv[1] if len(sys.argv) > 1 else ""
    files = sorted(SQL_DIR.glob(f"{prefix}*.sql"))
    if not files:
        sys.exit(f"Nessuna query in sql/ che inizi con '{prefix}'")

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DB_PATH)) as con:
        for path in files:
            print(f"\n== {path.name}")
            print(run_sql_file(con, path).to_string(index=False))


if __name__ == "__main__":
    main()
