"""Static report figures (Matplotlib).

These are the figures for the written findings. Interactive versions of the
ones that benefit from hover live in ``viz.interactive`` (D21).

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


@_styled
def regime_timeline(
    levels: pd.Series,
    spells: dict[str, pd.DataFrame],
    recessions: pd.DataFrame,
    title: str,
    note: str,
) -> Figure:
    """Real total-return index with recessions shaded, above one lane per regime.

    ``spells`` maps each regime, in lane order, to its runs of months and
    ``recessions`` lists recession runs; both have ``start`` and ``end``.
    """
    figure, (top, lanes) = plt.subplots(
        2, 1, figsize=(8.0, 5.0), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]}
    )
    for start, end in zip(recessions["start"], recessions["end"], strict=True):
        top.axvspan(start, end, color=GRID, linewidth=0)
    top.plot(levels.index, levels, color=SERIES_COLORS["real"], linewidth=LINE_WIDTH)
    top.set_yscale("log")
    top.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    top.set_ylabel("Real total-return index (log)")
    top.annotate(
        "Grey: NBER recessions",
        xy=(0.01, 0.97),
        xycoords="axes fraction",
        va="top",
        fontsize=7.5,
        color=TEXT_MUTED,
    )
    order = list(spells)
    for lane, name in enumerate(order):
        for start, end in zip(spells[name]["start"], spells[name]["end"], strict=True):
            lanes.axvspan(
                start,
                end + pd.offsets.MonthEnd(1),
                ymin=1 - (lane + 0.85) / len(order),
                ymax=1 - (lane + 0.15) / len(order),
                color=SERIES_COLORS["total"],
                linewidth=0,
            )
    lanes.set_ylim(0, len(order))
    lanes.set_yticks([len(order) - lane - 0.5 for lane in range(len(order))], order)
    lanes.tick_params(axis="y", length=0, labelsize=7.5)
    lanes.grid(False)
    top.set_title(title)
    _note(figure, note)
    return figure


@_styled
def group_comparison(
    tables: dict[str, pd.DataFrame], order: list[str], title: str, note: str
) -> Figure:
    """Annualised real return (with a 90% interval) and volatility per group, side by side.

    ``tables`` maps a definition label to a table with ``annual_mean_real``,
    ``annual_mean_real_se`` and ``annual_volatility``; the first definition
    is drawn with filled markers, the second hollow.
    """
    figure, (left, right) = plt.subplots(1, 2, figsize=(8.0, 3.4), sharey=True)
    y = np.arange(len(order))[::-1]
    offsets = [0.12, -0.12]
    for (label, table), offset, filled in zip(tables.items(), offsets, [True, False], strict=False):
        table = table.reindex(order)
        face = SERIES_COLORS["total"] if filled else "white"
        mean, se = table["annual_mean_real"], table["annual_mean_real_se"]
        left.errorbar(
            mean,
            y + offset,
            xerr=1.645 * se,
            fmt="o",
            markersize=5,
            color=SERIES_COLORS["total"],
            markerfacecolor=face,
            elinewidth=1.2,
            label=label,
        )
        right.plot(
            table["annual_volatility"],
            y + offset,
            "o",
            markersize=5,
            color=SERIES_COLORS["total"],
            markerfacecolor=face,
        )
    left.axvline(0, color=TEXT_MUTED, linewidth=0.8)
    left.set_yticks(y, order)
    left.set_title("Real return, annualised", fontsize=9, loc="left")
    right.set_title("Volatility, annualised", fontsize=9, loc="left")
    for axes in (left, right):
        axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        axes.grid(axis="y", visible=False)
    right.set_xlim(0, None)
    left.legend(loc="lower left", bbox_to_anchor=(0.0, 1.08), ncol=2, fontsize=8)
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXT, y=1.08)
    _note(figure, note)
    return figure


@_styled
def scatter_grid(
    panel: pd.DataFrame, y: str, columns: dict[str, str], title: str, note: str
) -> Figure:
    """One small scatter per driver against ``y``, with the least-squares line and r."""
    figure, grid = plt.subplots(2, 2, figsize=(8.0, 6.0), sharey=True)
    for axes, (column, label) in zip(grid.flat, columns.items(), strict=True):
        pair = panel[[column, y]].dropna()
        axes.scatter(
            pair[column], pair[y], s=14, color=SERIES_COLORS["total"], alpha=0.7, linewidth=0
        )
        slope, intercept = np.polyfit(pair[column], pair[y], 1)
        line = np.linspace(pair[column].min(), pair[column].max(), 50)
        axes.plot(line, intercept + slope * line, color=TEXT, linewidth=1.2)
        r = pair[column].corr(pair[y])
        axes.annotate(
            f"r = {r:+.2f}, {len(pair)} years",
            xy=(0.03, 0.97),
            xycoords="axes fraction",
            va="top",
            fontsize=8,
            color=TEXT,
            bbox={"boxstyle": "round,pad=0.2", "facecolor": "white", "edgecolor": "none"},
            zorder=4,
        )
        axes.axhline(0, color=TEXT_MUTED, linewidth=0.6, linestyle=":")
        axes.set_xlabel(label)
        axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    for axes in grid[:, 0]:
        axes.set_ylabel("Real total return that year")
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXT)
    figure.tight_layout()
    _note(figure, note)
    return figure


@_styled
def event_paths(paths: pd.DataFrame, highlight: list[str], title: str, note: str) -> Figure:
    """Every event's path in light grey, a few named ones darker, and the median in colour."""
    figure, axes = _new(height=3.8)
    change = paths - 1
    for name in change.columns:
        named = name in highlight
        axes.plot(
            change.index,
            change[name],
            color=TEXT_MUTED if named else GRID,
            linewidth=1.0 if named else 0.9,
            zorder=2 if named else 1,
        )
        if named:
            last = change[name].dropna()
            axes.annotate(
                name[:4],
                xy=(last.index[-1], last.iloc[-1]),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                fontsize=7.5,
                color=TEXT_MUTED,
            )
    median = change.median(axis=1)
    axes.plot(median.index, median, color=SERIES_COLORS["total"], linewidth=2.2, zorder=3)
    axes.annotate(
        "median",
        xy=(median.index[-1], median.iloc[-1]),
        xytext=(4, 0),
        textcoords="offset points",
        va="center",
        fontsize=8,
        color=TEXT,
    )
    axes.axvline(0, color=TEXT_MUTED, linewidth=0.8)
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.6, linestyle=":")
    axes.set_xlabel("Months from the start of the recession")
    axes.set_ylabel("Change since the month before")
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.xaxis.set_major_locator(MultipleLocator(6))
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def correlation_line(series: pd.Series, title: str, note: str) -> Figure:
    figure, axes = _new(height=3.4)
    axes.plot(series.index, series, color=SERIES_COLORS["total"], linewidth=LINE_WIDTH)
    axes.axhline(0, color=TEXT_MUTED, linewidth=0.8)
    axes.set_ylim(-1, 1)
    axes.set_ylabel("Correlation")
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def vix_vs_realized(frame: pd.DataFrame, title: str, note: str) -> Figure:
    """Month-end VIX against the next month's realised volatility, with the line of equality."""
    figure, axes = _new(width=5.6, height=4.6)
    pair = frame[["vix", "realized_next_month"]].dropna()
    axes.scatter(
        pair["vix"],
        pair["realized_next_month"],
        s=12,
        color=SERIES_COLORS["total"],
        alpha=0.6,
        linewidth=0,
    )
    top = float(max(pair.max())) * 1.05
    axes.plot([0, top], [0, top], color=TEXT_MUTED, linewidth=1.0)
    axes.annotate(
        "next month as volatile as VIX implied",
        xy=(top * 0.95, top * 0.95),
        xytext=(-4, 6),
        textcoords="offset points",
        rotation=45,
        rotation_mode="anchor",
        ha="right",
        fontsize=7.5,
        color=TEXT_MUTED,
    )
    axes.set_xlim(0, top)
    axes.set_ylim(0, top)
    axes.set_aspect("equal")
    axes.set_xlabel("VIX at month-end")
    axes.set_ylabel("Realised volatility next month (%)")
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def oos_r2_dots(table: pd.DataFrame, title: str, note: str) -> Figure:
    """Out-of-sample R-squared per predictor: filled for one month ahead, hollow for twelve."""
    figure, axes = _new(height=3.8)
    predictors = list(dict.fromkeys(table["predictor"]))
    y = np.arange(len(predictors))[::-1]
    for horizon, filled, offset in ((1, True, 0.12), (12, False, -0.12)):
        rows = table[table["horizon_months"] == horizon].set_index("predictor").reindex(predictors)
        axes.plot(
            rows["oos_r2"],
            y + offset,
            "o",
            markersize=5.5,
            color=SERIES_COLORS["total"],
            markerfacecolor=SERIES_COLORS["total"] if filled else "white",
            label=f"{horizon} month{'s' if horizon > 1 else ''} ahead",
        )
    axes.axvline(0, color=TEXT_MUTED, linewidth=0.9)
    axes.set_xlabel("Out-of-sample R-squared (right of zero: beat the historical average)")
    axes.set_yticks(y, predictors)
    axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.grid(axis="y", visible=False)
    axes.legend(loc="lower left", fontsize=8)
    axes.set_title(title)
    _note(figure, note)
    return figure


# M6 forecasts: the reference forecast is grey so the models stand out
# against it; models take the first two series hues.
FORECAST_COLORS = {
    "base_rate": TEXT_MUTED,
    "logistic": SERIES_COLORS["total"],
    "linear": SERIES_COLORS["total"],
    "boosting": SERIES_COLORS["real"],
    "garch": SERIES_COLORS["price"],
    "ewma": "#8c8c8c",
    "last_month": "#b3b3b3",
    "realized": TEXT,
}


@_styled
def skill_intervals(table: pd.DataFrame, title: str, xlabel: str, note: str) -> Figure:
    """One row per forecast: a point estimate with its 90% interval, against zero.

    ``table`` has ``label``, ``estimate``, ``low``, ``high`` and ``family``
    (which sets the colour).
    """
    figure, axes = _new(height=0.45 * len(table) + 1.3)
    y = np.arange(len(table))[::-1]
    for position, row in zip(y, table.to_dict("records"), strict=True):
        color = FORECAST_COLORS[row["family"]]
        axes.plot([row["low"], row["high"]], [position, position], color=color, linewidth=1.6)
        axes.plot(row["estimate"], position, "o", markersize=6, color=color)
    axes.axvline(0, color=TEXT_MUTED, linewidth=0.9)
    axes.set_yticks(y, table["label"])
    axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_xlabel(xlabel)
    axes.grid(axis="y", visible=False)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def calibration_panels(panels: dict[str, dict[str, pd.DataFrame]], title: str, note: str) -> Figure:
    """Observed frequency against the average forecast, one panel per task.

    ``panels`` maps a panel title to {forecast name: calibration table}.
    Points on the diagonal are well calibrated.
    """
    figure, axes_row = plt.subplots(1, len(panels), figsize=(8.0, 3.8))
    for axes, (panel_title, tables) in zip(np.atleast_1d(axes_row), panels.items(), strict=True):
        top = 0.0
        for name, frame in tables.items():
            axes.plot(
                frame["mean_forecast"],
                frame["observed_rate"],
                "o-",
                color=FORECAST_COLORS[name],
                markersize=4.5,
                linewidth=1.2,
                label=name.replace("_", " "),
            )
            top = max(top, float(frame[["mean_forecast", "observed_rate"]].max().max()))
        top = min(1.0, top * 1.1)
        axes.plot([0, top], [0, top], color=GRID, linewidth=1.2, zorder=0)
        axes.set_xlim(0, top)
        axes.set_ylim(0, top)
        axes.set_aspect("equal")
        axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        axes.set_xlabel("Average forecast")
        axes.set_title(panel_title, fontsize=9, loc="left")
    np.atleast_1d(axes_row)[0].set_ylabel("How often it happened")
    np.atleast_1d(axes_row)[0].legend(loc="upper left", fontsize=7.5)
    figure.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold", color=TEXT, y=1.02)
    _note(figure, note)
    return figure


@_styled
def probability_timeline(
    predictions: pd.DataFrame, models: list[str], title: str, note: str
) -> Figure:
    """Forecast probabilities over time; months the event followed are shaded."""
    figure, axes = _new(height=3.6)
    happened = predictions["outcome"] == 1
    runs = (happened != happened.shift()).cumsum()[happened]
    for _, run in runs.groupby(runs):
        start, end = run.index[0], run.index[-1] + pd.offsets.MonthEnd(1)
        axes.axvspan(start, end, color=GRID, linewidth=0)
    for name in ["base_rate", *models]:
        axes.plot(
            predictions.index,
            predictions[name],
            color=FORECAST_COLORS[name],
            linewidth=1.0 if name == "base_rate" else 1.2,
            label=name.replace("_", " "),
        )
    axes.set_ylim(0, 1)
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_ylabel("Forecast probability")
    axes.legend(loc="upper left", ncol=len(models) + 1, fontsize=8)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def volatility_forecasts(
    predictions: pd.DataFrame, forecasts: list[str], title: str, note: str
) -> Figure:
    """Realised volatility (thin, dark) and forecasts on a log scale."""
    figure, axes = _new(height=3.6)
    axes.plot(
        predictions.index,
        predictions["realized"],
        color=FORECAST_COLORS["realized"],
        linewidth=0.7,
        label="realised",
    )
    for name in forecasts:
        axes.plot(
            predictions.index,
            predictions[name],
            color=FORECAST_COLORS[name],
            linewidth=1.2,
            label=name,
        )
    axes.set_yscale("log")
    axes.yaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    axes.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    axes.set_ylabel("Annualised volatility (log scale)")
    axes.legend(loc="upper left", ncol=len(forecasts) + 1, fontsize=8)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def coefficient_heatmap(
    coefficients: pd.DataFrame, title: str, note: str, limit: float | None = None
) -> Figure:
    """Standardised coefficients: one row per feature, one column per refit year.

    ``limit`` caps the colour scale, so that a few extreme refits do not wash
    out the rest; values beyond it take the end colour.
    """
    values = coefficients.T.to_numpy(dtype=float)
    limit = limit or float(np.nanmax(np.abs(values)))
    figure, axes = _new(width=8.0, height=0.28 * len(coefficients.columns) + 1.4)
    image = axes.imshow(
        np.clip(values, -limit, limit),
        aspect="auto",
        cmap=_diverging(),
        norm=TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit),
        interpolation="nearest",
    )
    years = [f"{date:%Y}" for date in coefficients.index]
    step = 5
    axes.set_xticks(range(0, len(years), step), years[::step])
    axes.set_yticks(range(len(coefficients.columns)), list(coefficients.columns))
    axes.tick_params(length=0)
    axes.grid(False)
    for spine in axes.spines.values():
        spine.set_visible(False)
    colorbar = figure.colorbar(image, ax=axes, fraction=0.025, pad=0.01)
    colorbar.outline.set_visible(False)
    axes.set_title(title)
    _note(figure, note)
    return figure


# M7 strategy families take the categorical slots in fixed order; the
# benchmark is drawn in the text colour so every rule reads against it.
FAMILY_COLORS = {
    "buy and hold": TEXT,
    "moving average (daily)": SERIES_COLORS["total"],
    "moving average (monthly)": SERIES_COLORS["real"],
    "momentum": SERIES_COLORS["price"],
    "volatility target": "#f2a600",
}


@_styled
def strategy_growth(
    levels: pd.DataFrame, families: dict[str, str], title: str, note: str
) -> Figure:
    """Log-scale growth of $1 per strategy, each labelled at its end value."""
    figure, axes = _new(height=4.4)
    ends = []
    for name in levels.columns:
        series = levels[name].dropna()
        is_benchmark = families[name] == "buy and hold"
        axes.plot(
            series.index,
            series,
            color=FAMILY_COLORS[families[name]],
            linewidth=LINE_WIDTH if is_benchmark else 1.1,
            label=name,
        )
        ends.append((float(series.iloc[-1]), name))
    axes.set_yscale("log")
    axes.yaxis.set_major_locator(LogLocator(base=10))
    axes.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.0f}"))
    axes.legend(loc="upper left", fontsize=7.5)
    axes.set_ylabel("Value of $1 invested (log scale)")
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def risk_return_grid(
    table: pd.DataFrame, x: str, y: str, xlabel: str, ylabel: str, title: str, note: str
) -> Figure:
    """Every strategy variant as a point; headline settings labelled, others unlabelled.

    ``table`` has ``strategy``, ``family``, ``headline`` and the two columns.
    """
    figure, axes = _new(width=7.2, height=4.6)
    for family, part in table.groupby("family", sort=False):
        axes.scatter(
            part[x],
            part[y],
            s=[60 if h else 26 for h in part["headline"]],
            color=FAMILY_COLORS[str(family)],
            edgecolor="white",
            linewidth=1.5,
            label=str(family),
            zorder=3,
        )
    for row in table[table["headline"]].to_dict("records"):
        label = "buy and hold" if row["family"] == "buy and hold" else row["strategy"]
        axes.annotate(
            label,
            xy=(row[x], row[y]),
            xytext=(6, 4),
            textcoords="offset points",
            fontsize=7.5,
            color=TEXT,
            bbox={
                "boxstyle": "round,pad=0.15",
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.8,
            },
        )
    axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=1))
    axes.set_xlabel(xlabel)
    axes.set_ylabel(ylabel)
    axes.legend(loc="lower left", fontsize=7.5)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def cost_lines(
    table: pd.DataFrame, families: dict[str, str], dashed: list[str], title: str, note: str
) -> Figure:
    """Compound annual return against the cost per trade, one line per strategy.

    ``table`` is strategies x cost levels (basis points). Strategies in
    ``dashed`` share a family colour with another line and are drawn dashed.
    """
    figure, axes = _new(width=7.2, height=4.2)
    costs = [float(c) for c in table.columns]
    for name, row in table.iterrows():
        family = families[str(name)]
        axes.plot(
            costs,
            row.to_numpy(),
            "o--" if name in dashed else "o-",
            color=FAMILY_COLORS[family],
            linewidth=LINE_WIDTH if family == "buy and hold" else 1.2,
            markersize=4,
            label=str(name),
        )
    axes.set_xticks(costs, [f"{c:g} bps" for c in costs])
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_xlabel("Cost per trade (basis points of the value traded)")
    axes.set_ylabel("Compound annual return")
    axes.legend(loc="lower left", fontsize=7.5)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def ratio_by_start(ratio: pd.Series, title: str, ylabel: str, note: str) -> Figure:
    """A wealth ratio by start month, against 1 (no difference); below 1 shaded as a loss."""
    figure, axes = _new(height=3.6)
    values = ratio.to_numpy()
    axes.fill_between(
        ratio.index,
        values,
        1.0,
        where=values < 1,
        color=LOSS,
        alpha=0.25,
        linewidth=0,
        interpolate=True,
    )
    axes.fill_between(
        ratio.index,
        values,
        1.0,
        where=values >= 1,
        color=GAIN,
        alpha=0.25,
        linewidth=0,
        interpolate=True,
    )
    axes.plot(ratio.index, values, color=TEXT, linewidth=0.8)
    axes.axhline(1.0, color=TEXT_MUTED, linewidth=0.9)
    axes.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.2f}"))
    axes.set_ylabel(ylabel)
    axes.set_title(title)
    _note(figure, note)
    return figure


@_styled
def dip_outcomes(table: pd.DataFrame, title: str, note: str) -> Figure:
    """Share of start months where buying at once beat waiting, by dip size and horizon."""
    figure, axes = _new(width=7.2, height=3.6)
    for horizon, filled in ((120, True), (36, False)):
        part = table[table["horizon_months"] == horizon]
        axes.plot(
            part["dip"],
            part["share_lump_sum_ahead"],
            "o-",
            color=GAIN,
            markerfacecolor=GAIN if filled else "white",
            linewidth=1.2,
            markersize=6,
            label=f"held {horizon // 12} years",
        )
    axes.axhline(0.5, color=TEXT_MUTED, linewidth=0.9)
    axes.set_ylim(0.3, 0.8)
    axes.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axes.set_xlabel("Fall waited for, from the highest close since starting to wait")
    axes.set_ylabel("Starts where investing at once won")
    axes.legend(loc="upper left", fontsize=8)
    axes.set_title(title)
    _note(figure, note)
    return figure
