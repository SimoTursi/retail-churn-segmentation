"""GIF del README: chi riceve un'offerta al variare del tasso di recupero.

Usa le probabilità di churn e il CLV di reports/retention_targets.csv.
"""

from io import BytesIO

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, PercentFormatter
from PIL import Image

from src.data import PROJECT_ROOT
from src.targeting import NO_ACTION, OFFERS, assign_actions
from src.viz import EN_LABELS, FIGURES_DIR, MUTED, SERIES, TEXT_SECONDARY, set_style

TARGETS_PATH = PROJECT_ROOT / "reports" / "retention_targets.csv"
GIF_PATH = FIGURES_DIR / "24_targeting_animation.gif"
RECOVERIES = [r / 100 for r in range(10, 31, 2)]
KEY_SCENARIOS = {0.10, 0.20, 0.30}
COLORS = {NO_ACTION: MUTED, "Offerta leggera": SERIES[0], "Offerta forte": SERIES[1]}


def draw_frame(customers: pd.DataFrame, recovery: float) -> Image.Image:
    targets = assign_actions(customers, recovery)
    cost = targets["action"].map({o.name: o.cost for o in OFFERS}).fillna(0).sum()
    contacted = (targets["action"] != NO_ACTION).sum()
    net_return = targets["expected_return"].sum()

    fig, ax = plt.subplots(figsize=(9, 5.4))
    for action, color in COLORS.items():
        group = targets[targets["action"] == action]
        ax.scatter(
            group["clv_12m"],
            group["churn_probability"],
            s=10 if action == NO_ACTION else 20,
            color=color,
            edgecolors="white",
            linewidths=0.3,
            label=f"{EN_LABELS[action]} ({len(group):,})",
        )
    ax.set_xscale("log")
    ax.set_xlim(2, 400_000)
    ax.set_ylim(-0.03, 1)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"£{x:,.0f}"))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlabel("Customer value, next 12 months (log scale)")
    ax.set_ylabel("Churn probability")
    ax.set_title(f"If a strong offer wins back {recovery:.0%} of churners", pad=30)
    ax.text(
        0,
        1.03,
        f"contact {contacted:,} customers  ·  cost £{cost / 1000:.1f}k  ·  "
        f"expected net return £{net_return / 1000:.1f}k",
        transform=ax.transAxes,
        fontsize=11,
        color=TEXT_SECONDARY,
    )
    ax.legend(loc="upper right", markerscale=1.6)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.86, bottom=0.11)

    # Dimensione fissa: con bbox "tight" i fotogrammi sarebbero diversi tra loro.
    buffer = BytesIO()
    with plt.rc_context({"savefig.bbox": None}):
        fig.savefig(buffer, dpi=100)
    plt.close(fig)
    return Image.open(buffer).convert("RGB")


def main() -> None:
    set_style()
    customers = pd.read_csv(TARGETS_PATH, index_col="customer_id")
    customers = customers[["churn_probability", "clv_12m"]]
    frames = [draw_frame(customers, r) for r in RECOVERIES]
    palette = frames[-1].quantize(64)
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    frames[0].save(
        GIF_PATH,
        save_all=True,
        append_images=frames[1:],
        duration=[2500 if r in KEY_SCENARIOS else 250 for r in RECOVERIES],
        loop=0,
        optimize=True,
    )
    print(f"Salvato {GIF_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
