"""Static report figures (Matplotlib).

These are the figures for the written findings. Interactive versions for the
dashboard come in M8; drawing every chart twice now would only create two
copies to keep in sync.

Colour roles follow the project palette (validated for colour-vision
deficiency): blue / orange / aqua for the three return series, blue / red for
gains / losses. Two of the series colours sit below 3:1 contrast on white, so
lines are always labelled directly, and every figure has its table alongside
it in the report.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, LogLocator, MultipleLocator, PercentFormatter
from scipy.stats import t as stats_t

SERIES_COLORS = {"total": "#257de0", "real": "#f47230", "price": "#00b894"}
SERIES_LABELS = {
    "total": "Total return",
    "real": "Real total return",
    "price": "Price only",
}
GAIN, LOSS = "#257de0", "#ec4647"
TEXT, TEXT_MUTED, GRID = "#191919", "#666666", "#e6e6e6"
LINE_WIDTH = 1.6

# Applied per figure through rc_context, so importing this module never
# changes Matplotlib's global settings for anyone else.
STYLE = {
    "font.size": 9,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_MUTED,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlecolor": TEXT,
    "axes.titlelocation": "left",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "xtick.color": TEXT_MUTED,
    "ytick.color": TEXT_MUTED,
    "legend.frameon": False,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
}


def _styled[**P](build: Callable[P, Figure]) -> Callable[P, Figure]:
    @functools.wraps(build)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> Figure:
        with plt.rc_context(STYLE):
            return build(*args, **kwargs)

    return wrapper


def _new(width: float = 8.0, height: float = 4.2) -> tuple[Figure, Axes]:
    figure, axes = plt.subplots(figsize=(width, height))
    return figure, axes


def _note(figure: Figure, text: str) -> None:
    figure.text(0.01, -0.02, text, fontsize=7.5, color=TEXT_MUTED, ha="left", va="top", wrap=True)


def save(figure: Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        figure.savefig(path)
    plt.close(figure)
    return path


@_styled
def growth_of_one_dollar(levels: pd.DataFrame, title: str, note: str) -> Figure:
    """Log-scale growth of $1 for each column of ``levels`` (price, total, real)."""
    figure, axes = _new()
    growth = levels / levels.iloc[0]
    for name in ["total", "real", "price"]:
        series = growth[name].dropna()
        axes.plot(series.index, series, color=SERIES_COLORS[name], linewidth=LINE_WIDTH)
        axes.annotate(
            f"{SERIES_LABELS[name]}  ${series.iloc[-1]:,.0f}",
            xy=(series.index[-1], series.iloc[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            color=TEXT,
            fontsize=8,
        )
    axes.set_yscale("log")
    axes.yaxis.set_major_locator(LogLocator(base=10))
    axes.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.0f}"))
    axes.set_title(title)
    axes.legend(
        [SERIES_LABELS[n] for n in ["total", "real", "price"]],
        loc="upper left",
        fontsize=8,
    )
    _note(figure, note)
    return figure


@_styled
def underwater(
    drawdown: pd.Series, labelled: list[tuple[pd.Timestamp, str]], title: str, note: str
) -> Figure:
    """Drawdown from the running peak over time, with a few episodes labelled."""
    figure, axes = _new(height=3.6)
    axes.fill_between(drawdown.index, drawdown, 0, color=LOSS, alpha=0.35, linewidth=0)
    axes.plot(drawdown.index, drawdown, color=LOSS, linewidth=0.8)
    for when, text in labelled:
        depth = drawdown.loc[when]
        axes.annotate(
            f"{text}\n{depth:.0%}",
            xy=(when, depth),
            xytext=(0, -6),
            textcoords="offset points",
            ha="center",
            va="top",
            fontsize=7.5,
            color=TEXT,
        )
    axes.set_ylim(-1.05, 0.02)
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def calendar_year_bars(annual: pd.Series, title: str, note: str) -> Figure:
    figure, axes = _new(height=3.8)
    colors = np.where(annual.to_numpy() >= 0, GAIN, LOSS)
    axes.bar(annual.index, annual.to_numpy(), color=colors, width=0.8, linewidth=0)
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.8)
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    for position in [int(annual.to_numpy().argmax()), int(annual.to_numpy().argmin())]:
        year, value = annual.index[position], float(annual.iloc[position])
        axes.annotate(
            f"{year}: {value:+.0%}",
            xy=(year, value),
            xytext=(0, 4 if value > 0 else -4),
            textcoords="offset points",
            ha="center",
            va="bottom" if value > 0 else "top",
            fontsize=7.5,
            color=TEXT,
        )
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def horizon_ranges(tables: dict[str, pd.DataFrame], title: str, note: str) -> Figure:
    """Range of rolling annualised returns by holding period, one panel per series.

    Thin line: worst to best window. Thick bar: 10th to 90th percentile.
    Dot: median. The axis is capped at ``limit`` so that one extreme 1-year
    rebound (1932-33) does not flatten every other range; a clipped value is
    printed at the edge it crosses.
    """
    limit = (-0.75, 0.75)
    figure, panels = plt.subplots(1, len(tables), figsize=(8, 3.8), sharey=True)
    for axes, (name, table) in zip(np.atleast_1d(panels), tables.items(), strict=True):
        positions = np.arange(len(table))
        color = SERIES_COLORS[name]
        axes.vlines(positions, table["worst"], table["best"], color=color, linewidth=1.0)
        axes.vlines(positions, table["p10"], table["p90"], color=color, linewidth=7, alpha=0.45)
        axes.scatter(
            positions,
            table["median"],
            color=color,
            s=30,
            zorder=3,
            edgecolor="white",
            linewidth=1.5,
        )
        for x, median in zip(positions, table["median"], strict=True):
            axes.annotate(
                f"{median:.1%}",
                xy=(x, median),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                fontsize=7.5,
                color=TEXT,
            )
        for x, best in zip(positions, table["best"], strict=True):
            if best > limit[1]:
                axes.annotate(
                    f"best {best:+.0%}",
                    xy=(x, limit[1]),
                    xytext=(4, -2),
                    textcoords="offset points",
                    va="top",
                    fontsize=7,
                    color=TEXT_MUTED,
                )
        axes.axhline(0, color=TEXT_MUTED, linewidth=0.8)
        axes.set_ylim(*limit)
        axes.set_xticks(positions, [f"{h}y" for h in table.index])
        axes.set_title(SERIES_LABELS[name], fontsize=9.5)
        axes.grid(axis="x", visible=False)
    np.atleast_1d(panels)[0].yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    np.atleast_1d(panels)[0].set_ylabel("Annualised return")
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXT)
    _note(figure, note)
    return figure


@_styled
def share_positive(tables: dict[str, pd.DataFrame], title: str, note: str) -> Figure:
    """Share of rolling windows with a gain, with the block-bootstrap interval."""
    figure, axes = _new(height=3.6)
    offsets = {"total": -0.08, "real": 0.08}
    # Direct labels sit left of the leftmost marker so they never cross a whisker.
    label_x = min(offsets.values())
    for name, table in tables.items():
        x = np.arange(len(table)) + offsets.get(name, 0.0)
        share = table["share_positive"].to_numpy()
        error = np.vstack(
            [share - table["share_positive_ci_low"], table["share_positive_ci_high"] - share]
        )
        axes.errorbar(
            x,
            share,
            yerr=error,
            fmt="o",
            color=SERIES_COLORS[name],
            markersize=6,
            capsize=0,
            linewidth=1.4,
            label=SERIES_LABELS[name],
        )
        axes.annotate(
            SERIES_LABELS[name],
            xy=(label_x, share[0]),
            xytext=(-8, 0),
            textcoords="offset points",
            ha="right",
            va="center",
            fontsize=7.5,
            color=TEXT,
        )
    first_table = next(iter(tables.values()))
    axes.set_xticks(
        np.arange(len(first_table)), [f"{h} year{'s' if h > 1 else ''}" for h in first_table.index]
    )
    # Leave room on the left for the direct labels, clear of the y tick labels.
    axes.set_xlim(-1.3, len(first_table) - 0.5)
    axes.set_ylim(0.5, 1.02)
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.legend(loc="lower right", fontsize=8)
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def decade_bars(decades: pd.DataFrame, column: str, title: str, note: str) -> Figure:
    """One bar per decade; decades built on averaged prices are hatched."""
    figure, axes = _new(height=3.8)
    values = decades[column].to_numpy()
    colors = np.where(values >= 0, GAIN, LOSS)
    bars = axes.bar(decades.index, values, color=colors, width=0.75, linewidth=0)
    for bar, basis, complete in zip(bars, decades["basis"], decades["complete"], strict=True):
        if basis != "close":
            bar.set_hatch("////")
            bar.set_edgecolor("white")
            bar.set_alpha(0.6)
        if not complete:
            bar.set_alpha(0.6)
    for bar, value in zip(bars, values, strict=True):
        axes.annotate(
            f"{value:+.1%}",
            xy=(bar.get_x() + bar.get_width() / 2, value),
            xytext=(0, 3 if value >= 0 else -3),
            textcoords="offset points",
            ha="center",
            va="bottom" if value >= 0 else "top",
            fontsize=7,
            color=TEXT,
        )
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.8)
    # Whole-number ticks: the default 2.5% steps print as "12%" for 12.5%.
    axes.yaxis.set_major_locator(MultipleLocator(0.05))
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.tick_params(axis="x", labelrotation=45)
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def rolling_line(
    rolling: pd.Series, shade_before: pd.Timestamp | None, title: str, note: str
) -> Figure:
    figure, axes = _new(height=3.6)
    axes.plot(rolling.index, rolling, color=SERIES_COLORS["real"], linewidth=LINE_WIDTH)
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.8)
    if shade_before is not None:
        axes.axvspan(rolling.index[0], shade_before, color=GRID, alpha=0.6, linewidth=0)
        axes.annotate(
            "Monthly-average prices",
            xy=(rolling.index[0], axes.get_ylim()[1]),
            xytext=(4, -4),
            textcoords="offset points",
            va="top",
            fontsize=7.5,
            color=TEXT_MUTED,
        )
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_xlabel("Start of 10-year holding period")
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def break_even_years(episodes: pd.DataFrame, title: str, note: str) -> Figure:
    """Years from the price peak back to even, on price, total and real returns.

    One row per episode, oldest at the top, log axis. A hollow marker means
    the investor was still below even when the data ends, so the true value
    is longer than shown.
    """
    rows = episodes.sort_values("peak", ascending=False)
    figure, axes = _new(height=0.32 * len(rows) + 1.2)
    y = np.arange(len(rows))
    columns = {
        name: rows[f"years_to_even_{name}"].to_numpy() for name in ("price", "total", "real")
    }
    stacked = np.vstack(list(columns.values()))
    axes.hlines(y, stacked.min(axis=0), stacked.max(axis=0), color=GRID, linewidth=2, zorder=1)
    for name in ("price", "total", "real"):
        done = rows[f"{name}_recovered"].to_numpy()
        color = SERIES_COLORS[name]
        axes.scatter(
            columns[name][done], y[done], s=34, color=color, zorder=3, label=SERIES_LABELS[name]
        )
        axes.scatter(
            columns[name][~done], y[~done], s=34, facecolor="white", edgecolor=color, zorder=3
        )
    labels = [f"{p:%b %Y}  ({d:.0%})" for p, d in zip(rows["peak"], rows["depth"], strict=True)]
    axes.set_yticks(y, labels)
    axes.set_xscale("log")
    ticks = [0.25, 0.5, 1, 2, 5, 10, 25]
    axes.set_xticks(ticks, [f"{t:g}" for t in ticks])
    axes.set_xlabel("Years from the price peak until back to even")
    axes.grid(axis="y", visible=False)
    axes.legend(loc="lower right", fontsize=8)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def returns_after_declines(
    events: pd.DataFrame, everyday: pd.DataFrame, series: str, title: str, note: str
) -> Figure:
    """Forward returns after each decline threshold, one panel per horizon.

    Dots are individual events, the dark tick is their median. The grey band
    is the 10th to 90th percentile of the forward return from every day, and
    the grey line its median: the baseline an event has to beat.
    """
    horizons = list(everyday.index)
    thresholds = sorted(events["threshold"].unique())
    figure, panels = plt.subplots(1, len(horizons), figsize=(8, 3.6), sharey=True)
    rng = np.random.default_rng(7)  # fixed jitter so the figure is reproducible
    for axes, years in zip(np.atleast_1d(panels), horizons, strict=True):
        base = everyday.loc[years]
        axes.axhspan(base["p10"], base["p90"], color=GRID, alpha=0.8, linewidth=0)
        axes.axhline(base["median"], color=TEXT_MUTED, linewidth=1.0)
        for x, threshold in enumerate(thresholds):
            values = events.loc[events["threshold"] == threshold, f"{series}_{years}y"].dropna()
            jitter = rng.uniform(-0.18, 0.18, len(values))
            axes.scatter(
                x + jitter, values, s=12, color=SERIES_COLORS[series], alpha=0.55, linewidth=0
            )
            axes.hlines(values.median(), x - 0.28, x + 0.28, color=TEXT, linewidth=1.8)
        axes.axhline(0, color=TEXT_MUTED, linewidth=0.6, linestyle=":")
        axes.set_xticks(range(len(thresholds)), [f"{t:.0%}" for t in thresholds])
        axes.set_xlabel("Decline reached")
        axes.set_title(f"Next {years} year{'s' if years > 1 else ''}", fontsize=9.5)
        axes.grid(axis="x", visible=False)
    first = np.atleast_1d(panels)[0]
    first.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    first.set_ylabel("Annualised total return")
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXT)
    _note(figure, note)
    return figure


def _diverging() -> LinearSegmentedColormap:
    # Loss red through a neutral grey to gain blue: polarity, never a rainbow.
    return LinearSegmentedColormap.from_list("gain_loss", [LOSS, "#f0f0f0", GAIN])


@_styled
def return_heatmap(grid: pd.DataFrame, limit: float, title: str, note: str) -> Figure:
    """Year x month grid of returns, colour clipped at +/- ``limit``."""
    figure, axes = _new(height=3.4)
    image = axes.imshow(
        grid.T.to_numpy(dtype=float),
        aspect="auto",
        cmap=_diverging(),
        norm=TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit),
        interpolation="nearest",
        extent=(grid.index[0] - 0.5, grid.index[-1] + 0.5, len(grid.columns) - 0.5, -0.5),
    )
    axes.set_yticks(range(len(grid.columns)), list(grid.columns))
    axes.grid(False)
    colorbar = figure.colorbar(image, ax=axes, fraction=0.025, pad=0.01)
    colorbar.ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    colorbar.outline.set_visible(False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def bucket_means(
    table: pd.DataFrame, overall: float, scale: float, unit: str, title: str, note: str
) -> Figure:
    """Mean per bucket with a 90% t-interval; buckets significant after adjustment are labelled.

    ``scale`` converts the stored decimals for display (100 for percent, 10,000
    for basis points) and ``unit`` names the result on the axis.
    """
    figure, axes = _new(height=3.4)
    x = np.arange(len(table))
    mean = table["mean"].to_numpy() * scale
    half = (
        stats_t.ppf(0.95, table["count"] - 1)
        * table["std"].to_numpy()
        / np.sqrt(table["count"].to_numpy())
        * scale
    )
    # The average line is explained in the note: any label on the line itself
    # lands on a whisker for at least one bucket.
    axes.axhline(overall * scale, color=TEXT_MUTED, linewidth=1.0)
    axes.vlines(x, mean - half, mean + half, color=SERIES_COLORS["total"], linewidth=1.4)
    axes.scatter(x, mean, s=34, color=SERIES_COLORS["total"], zorder=3)
    flagged = table["welch_p_adjusted"].to_numpy() < 0.05
    if flagged.any():
        # Room under the lowest whisker for the labels hung below it.
        low, high = float((mean - half).min()), float((mean + half).max())
        axes.set_ylim(low - 0.18 * (high - low), None)
    for position, (name, row) in enumerate(table.iterrows()):
        if row["welch_p_adjusted"] < 0.05:
            axes.annotate(
                f"{name}: adjusted p = {row['welch_p_adjusted']:.3f}",
                xy=(position, mean[position] - half[position]),
                xytext=(0, -6),
                textcoords="offset points",
                ha="center",
                va="top",
                fontsize=7.5,
                color=TEXT,
            )
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.6, linestyle=":")
    axes.set_xticks(x, list(table.index))
    axes.set_ylabel(unit)
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, f"{note} Grey line: average of all.")
    return figure


@_styled
def stability_heatmap(
    table: pd.DataFrame, columns: list[str], scale: float, fmt: str, title: str, note: str
) -> Figure:
    """Bucket-minus-rest difference in each sub-period, printed in each cell."""
    values = table[columns].to_numpy(dtype=float) * scale
    limit = float(np.nanmax(np.abs(values)))
    figure, axes = _new(width=8.0, height=0.3 * len(table) + 1.4)
    axes.imshow(
        values,
        aspect="auto",
        cmap=_diverging(),
        norm=TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit),
    )
    for (row, col), value in np.ndenumerate(values):
        axes.text(col, row, format(value, fmt), ha="center", va="center", fontsize=7.5, color=TEXT)
    labels = [c.replace("full_sample", "All years") for c in columns]
    axes.set_xticks(range(len(columns)), labels)
    axes.set_yticks(range(len(table)), list(table.index))
    axes.tick_params(length=0)
    axes.grid(False)
    for spine in axes.spines.values():
        spine.set_visible(False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def bucket_strip(
    values: pd.Series, buckets: np.ndarray, order: list[str], title: str, note: str
) -> Figure:
    """Every observation per bucket, with the bucket mean as a dark tick."""
    figure, axes = _new(height=3.6)
    rng = np.random.default_rng(7)
    data = pd.DataFrame({"value": values.to_numpy(), "bucket": buckets})
    for x, name in enumerate(order):
        group = data.loc[data["bucket"] == name, "value"]
        jitter = rng.uniform(-0.2, 0.2, len(group))
        axes.scatter(x + jitter, group, s=16, color=SERIES_COLORS["total"], alpha=0.6, linewidth=0)
        axes.hlines(group.mean(), x - 0.3, x + 0.3, color=TEXT, linewidth=2)
        axes.annotate(
            f"mean {group.mean():+.1%}",
            xy=(x + 0.3, group.mean()),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=7.5,
            color=TEXT,
            bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "edgecolor": "none"},
            zorder=4,
        )
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.6, linestyle=":")
    axes.set_xticks(range(len(order)), order)
    axes.set_xlim(-0.6, len(order) - 0.1)
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def volatility_by_month(table: pd.DataFrame, title: str, note: str) -> Figure:
    """Median realised volatility per calendar month (dot) and its mean (hollow)."""
    figure, axes = _new(height=3.4)
    x = np.arange(len(table))
    axes.vlines(x, table["median"], table["mean"], color=GRID, linewidth=2)
    axes.scatter(x, table["median"], s=34, color=SERIES_COLORS["total"], zorder=3, label="Median")
    axes.scatter(
        x,
        table["mean"],
        s=34,
        facecolor="white",
        edgecolor=SERIES_COLORS["total"],
        zorder=3,
        label="Mean (pulled up by crash months)",
    )
    axes.set_xticks(x, list(table.index))
    axes.yaxis.set_major_locator(MultipleLocator(0.04))
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_ylabel("Annualised daily volatility")
    axes.set_ylim(0, None)
    axes.legend(loc="lower left", fontsize=8)
    axes.grid(axis="x", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure
