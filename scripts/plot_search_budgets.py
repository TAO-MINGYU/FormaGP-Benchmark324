"""Plot matched short-budget outcomes and the separate 900-second archive."""

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter


METHODS = {
    "FormaGP": ("#285d98", "o"),
    "PySR": ("#ab5652", "^"),
    "Operon": ("#3d7b66", "s"),
    "DSR": ("#7b6294", "D"),
}
METRICS = [
    ("formula_recovered", "formula_denominator", "(a) Confirmed formula recovery"),
    ("selected_nrmse_le_0_1", "prediction_denominator", "(b) Selected test NRMSE ≤ 0.1"),
]


def plot(scorecard, output):
    with scorecard.open(newline="") as stream:
        rows = {(r["method"], int(r["search_budget_seconds"])): r for r in csv.DictReader(stream)}

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5,
                         "text.color": "#26313d", "axes.labelcolor": "#26313d",
                         "axes.titlesize": 10, "pdf.fonttype": 42})
    figure, panels = plt.subplots(1, 2, figsize=(7.15, 3.00), sharey=True)
    figure.subplots_adjust(left=.08, right=.98, top=.76, bottom=.27, wspace=.16)

    for panel, (field, denominator, title) in zip(panels, METRICS, strict=True):
        panel.set_title(title, loc="left", fontweight="semibold", pad=11)
        for method, (color, marker) in METHODS.items():
            short_a, short_b, archive = [100 * int(rows[method, b][field]) /
                                        int(rows[method, b][denominator]) for b in (300, 600, 900)]
            panel.plot([300, 600], [short_a, short_b], color=color, linewidth=1.4, marker=marker,
                       markerfacecolor="white", markeredgewidth=1.3, markersize=5.2)
            panel.plot(900, archive, color=color, marker=marker, linestyle="none",
                       markerfacecolor="white", markeredgewidth=1.35, markersize=5.2)

        panel.axvline(755, color="#c2ccd4", linestyle=(0, (2, 3)), linewidth=.8)
        panel.set(xlim=(248, 959), ylim=(19, 92), xticks=[300, 600, 900],
                  xticklabels=["300", "600", "900\n(archive)"], yticks=[20, 40, 60, 80])
        panel.yaxis.set_major_formatter(PercentFormatter(xmax=100))
        panel.grid(axis="y", color="#e2e7ec", linewidth=.55)
        panel.spines[["top", "right", "left"]].set_visible(False)
        panel.spines["bottom"].set_color("#a9b3bb")
        panel.tick_params(axis="y", length=0)
        panel.tick_params(axis="x", length=2, color="#a9b3bb")

    figure.supxlabel("Requested search budget (s)", y=.071, fontsize=9.5)
    figure.legend(handles=[Line2D([], [], label=name, color=color, marker=marker,
                                 markerfacecolor="white", markersize=5.2, linewidth=1.4)
                           for name, (color, marker) in METHODS.items()],
                  loc="upper center", bbox_to_anchor=(.52, .98), ncols=4, frameon=False)
    figure.savefig(output)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scorecard", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    plot(arguments.scorecard, arguments.output)
