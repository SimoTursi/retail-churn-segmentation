"""Heatmap della retention per coorte, dalla tabella creata in SQL.

Richiede la tabella `cohort_retention` (sql/04_cohort_retention.sql).
"""

import duckdb
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from src.data import PROJECT_ROOT
from src.sql_runner import DB_PATH
from src.viz import PRIMARY, TEXT, TEXT_SECONDARY, save_fig, set_style

# Esclude la coorte 2009-12 (contiene clienti già esistenti) e l'attività di
# dicembre 2011 (i dati si fermano al giorno 9).
QUERY = """
    SELECT cohort_month, months_since_first, cohort_size, retention_pct
    FROM cohort_retention
    WHERE cohort_month > '2009-12-01'
      AND activity_month < '2011-12-01'
      AND months_since_first BETWEEN 1 AND 12
"""


def plot_cohorts(cohorts: pd.DataFrame) -> plt.Figure:
    table = cohorts.pivot(
        index="cohort_month", columns="months_since_first", values="retention_pct"
    )
    sizes = cohorts.groupby("cohort_month")["cohort_size"].first()
    cmap = LinearSegmentedColormap.from_list("blues", ["#eef5fd", PRIMARY, "#123f73"])
    vmax = table.max().max()

    fig, ax = plt.subplots(figsize=(9, 8))
    ax.pcolormesh(
        table.to_numpy(), cmap=cmap, vmin=0, vmax=vmax, edgecolors="white", linewidth=2
    )
    for i, row in enumerate(table.to_numpy()):
        for j, value in enumerate(row):
            if pd.notna(value):
                color = "white" if value > 0.45 * vmax else TEXT
                ax.text(
                    j + 0.5,
                    i + 0.5,
                    f"{value:.0f}",
                    ha="center",
                    va="center",
                    fontsize=9,
                    color=color,
                )
    ax.set_xticks([j + 0.5 for j in range(table.shape[1])], table.columns)
    ax.set_yticks(
        [i + 0.5 for i in range(len(table))],
        [f"{month:%b %Y}  (n={sizes[month]:,})" for month in table.index],
    )
    ax.invert_yaxis()
    ax.grid(False)
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    ax.set_xlabel("Months since first purchase")
    ax.set_title("About 1 in 5 new customers buys again the next month", pad=28)
    ax.text(
        0,
        1.015,
        "% of each cohort that bought in that month · cohort = month of first purchase",
        transform=ax.transAxes,
        color=TEXT_SECONDARY,
    )
    return fig


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        cohorts = con.execute(QUERY).df()
    set_style()
    path = save_fig(plot_cohorts(cohorts), "23_cohort_retention")
    print(f"Salvato {path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
