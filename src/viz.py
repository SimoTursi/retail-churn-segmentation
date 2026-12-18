"""Stile comune per i grafici del progetto (matplotlib)."""

from pathlib import Path

import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"

# Palette categoriale validata (slot in ordine fisso, mai ciclati).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
PRIMARY = SERIES[0]
MUTED = "#b8b8b8"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"


def set_style() -> None:
    plt.rcParams.update(
        {
            "figure.figsize": (9, 4.5),
            "figure.dpi": 110,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT_SECONDARY,
            "axes.titlecolor": TEXT,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlepad": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "axes.prop_cycle": plt.cycler(color=SERIES),
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": TEXT_SECONDARY,
            "ytick.color": TEXT_SECONDARY,
            "lines.linewidth": 2,
            "font.size": 10,
            "legend.frameon": False,
        }
    )


def save_fig(fig, name: str) -> Path:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f"{name}.png"
    fig.savefig(path)
    return path


# Etichette in inglese per le figure mostrate nel README.
EN_LABELS = {
    "Migliori clienti": "Best customers",
    "In calo": "Slipping",
    "Recenti occasionali": "Recent, occasional",
    "Persi": "Lost",
    "Offerta forte": "Strong offer",
    "Offerta leggera": "Light offer",
    "Nessuna azione": "No action",
    "Logistica": "Logistic regression",
    "XGBoost": "XGBoost",
    "Baseline: recency": "Baseline: recency",
}
