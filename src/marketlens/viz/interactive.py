"""Interactive Plotly figures, saved as standalone HTML.

Same colour roles as ``viz.static``. Each figure carries the details a reader
would otherwise have to look up in a table (dates, depths, durations) in its
hover text. The HTML loads plotly.js from its CDN, which keeps each file small
but means viewing it needs an internet connection.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from marketlens.viz.static import GRID, LOSS, SERIES_COLORS, SERIES_LABELS, TEXT, TEXT_MUTED

# Episode classes are ordered by severity, so they share one hue at
# increasing strength rather than four unrelated colours.
CLASS_SHADES = {
    "correction": "rgba(236, 70, 71, 0.10)",
    "bear market": "rgba(236, 70, 71, 0.22)",
    "severe bear market": "rgba(236, 70, 71, 0.36)",
}

LAYOUT = {
    "template": "simple_white",
    "font": {"family": "Helvetica, Arial, sans-serif", "size": 12, "color": TEXT},
    # Title pinned to the top edge; legends and buttons sit on a row below it.
    "title": {"x": 0.01, "xanchor": "left", "y": 0.98, "yanchor": "top", "font": {"size": 16}},
    "legend": {"orientation": "h", "x": 0.0, "y": 1.02, "yanchor": "bottom"},
    "hoverlabel": {"bgcolor": "white", "font": {"color": TEXT}},
    "margin": {"l": 70, "r": 30, "t": 110, "b": 60},
}


def _style(figure: go.Figure, title: str) -> go.Figure:
    figure.update_layout(**LAYOUT, title_text=title)
    figure.update_xaxes(showgrid=False, linecolor=GRID, tickfont={"color": TEXT_MUTED})
    figure.update_yaxes(
        gridcolor=GRID, showgrid=True, linecolor=GRID, tickfont={"color": TEXT_MUTED}
    )
    return figure


def _date(value: pd.Timestamp | None) -> str:
    return "not yet" if value is None or pd.isna(value) else f"{value:%d %b %Y}"


def drawdown_explorer(close: pd.Series, episodes: pd.DataFrame, title: str) -> go.Figure:
    """Daily price drawdown with every correction and bear market shaded.

    Hovering a trough shows the episode's dates, depth and time to recover.
    """
    drawdown = (close / close.cummax() - 1.0).round(4)
    figure = go.Figure()
    figure.add_trace(
        go.Scattergl(
            x=drawdown.index,
            y=drawdown,
            mode="lines",
            line={"color": LOSS, "width": 1},
            fill="tozeroy",
            fillcolor="rgba(236, 70, 71, 0.18)",
            name="Below previous high",
            hovertemplate="%{x|%d %b %Y}<br>%{y:.1%} below the high<extra></extra>",
        )
    )
    shown = episodes[episodes["depth_class"].isin(CLASS_SHADES)]
    records = shown.to_dict("records")
    for row in records:
        end = row["recovery"] if row["recovered"] else close.index[-1]
        figure.add_vrect(
            x0=row["peak"],
            x1=end,
            fillcolor=CLASS_SHADES[row["depth_class"]],
            line_width=0,
            layer="below",
        )
    hover = [
        f"<b>{row['depth_class'].capitalize()}</b><br>"
        f"Peak {_date(row['peak'])}<br>Trough {_date(row['trough'])} ({row['depth']:.1%})<br>"
        f"Back to the old high: {_date(row['recovery'])}<br>"
        f"{row['days_peak_to_recovery'] / 365.25:.1f} years peak to recovery"
        + ("" if row["recovered"] else " so far")
        for row in records
    ]
    figure.add_trace(
        go.Scatter(
            x=shown["trough"],
            y=shown["depth"],
            mode="markers",
            marker={"color": TEXT, "size": 7, "symbol": "triangle-up"},
            name="Trough (hover for details)",
            hovertext=hover,
            hoverinfo="text",
        )
    )
    figure.update_yaxes(tickformat=".0%", range=[-0.9, 0.02], title_text="Below previous high")
    figure.update_xaxes(rangeslider={"visible": True, "thickness": 0.06})
    figure.update_layout(height=580)
    return _style(figure, title)


def break_even_explorer(episodes: pd.DataFrame, title: str) -> go.Figure:
    """Years back to even after each bear market, on price, total and real returns."""
    rows = episodes.sort_values("peak")
    labels = [f"{p:%b %Y} ({d:.0%})" for p, d in zip(rows["peak"], rows["depth"], strict=True)]
    figure = go.Figure()
    for name in ("price", "total", "real"):
        years = rows[f"years_to_even_{name}"]
        done = rows[f"{name}_recovered"]
        when = rows["recovery"] if name == "price" else rows[f"{name}_even"]
        figure.add_trace(
            go.Scatter(
                x=years,
                y=labels,
                mode="markers",
                name=SERIES_LABELS[name],
                marker={
                    "color": np.where(done, SERIES_COLORS[name], "white").tolist(),
                    "line": {"color": SERIES_COLORS[name], "width": 1.5},
                    "size": 10,
                },
                customdata=np.column_stack(
                    [[_date(w) for w in when], np.where(done, "", " so far")]
                ),
                hovertemplate=(
                    f"<b>%{{y}}</b><br>{SERIES_LABELS[name]}: back to even "
                    "%{customdata[0]}<br>%{x:.1f} years%{customdata[1]}<extra></extra>"
                ),
            )
        )
    figure.update_xaxes(
        type="log",
        title_text="Years from the price peak until back to even",
        tickvals=[0.25, 0.5, 1, 2, 5, 10, 25],
    )
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_layout(height=160 + 34 * len(rows))
    return _style(figure, title)


def returns_after_declines_explorer(
    event_sets: dict[str, pd.DataFrame], everyday: pd.DataFrame, title: str
) -> go.Figure:
    """Each event's forward total return, one panel per horizon.

    ``event_sets`` maps a definition name to its event list; buttons switch
    between them. The grey band is the 10th-90th percentile from every day
    and the grey line its median.
    """
    horizons = list(everyday.index)
    figure = make_subplots(
        rows=1,
        cols=len(horizons),
        shared_yaxes=True,
        subplot_titles=[f"Next {h} year{'s' if h > 1 else ''}" for h in horizons],
        horizontal_spacing=0.04,
    )
    first = next(iter(event_sets))
    visible: dict[str, list[bool]] = {name: [] for name in event_sets}
    rng = np.random.default_rng(7)  # fixed jitter so reruns give the same picture
    for col, years in enumerate(horizons, start=1):
        base = everyday.loc[years]
        figure.add_hrect(
            y0=base["p10"],
            y1=base["p90"],
            fillcolor=GRID,
            line_width=0,
            layer="below",
            row=1,
            col=col,
        )
        figure.add_hline(y=base["median"], line={"color": TEXT_MUTED, "width": 1}, row=1, col=col)
        for name, events in event_sets.items():
            thresholds = sorted(events["threshold"].unique())
            for x, threshold in enumerate(thresholds):
                column = f"total_{years}y"
                subset = events[(events["threshold"] == threshold) & events[column].notna()]
                figure.add_trace(
                    go.Scatter(
                        x=x + rng.uniform(-0.2, 0.2, len(subset)),
                        y=subset[column],
                        mode="markers",
                        marker={"color": SERIES_COLORS["total"], "size": 7, "opacity": 0.6},
                        customdata=np.column_stack(
                            [subset["date"].dt.strftime("%d %b %Y"), subset["drawdown_from_high"]]
                        ),
                        hovertemplate=(
                            f"Decline reached {threshold:.0%} on " + "%{customdata[0]}<br>"
                            "Index then %{customdata[1]:.1%} below its all-time high<br>"
                            f"Next {years}y: " + "%{y:.1%} a year<extra></extra>"
                        ),
                        showlegend=False,
                        visible=name == first,
                    ),
                    row=1,
                    col=col,
                )
                for other in event_sets:
                    visible[other].append(other == name)
            figure.update_xaxes(
                tickvals=list(range(len(thresholds))),
                ticktext=[f"{t:.0%}" for t in thresholds],
                title_text="Decline reached",
                row=1,
                col=col,
            )
    figure.update_yaxes(tickformat=".0%", zeroline=True, zerolinecolor=TEXT_MUTED)
    figure.update_yaxes(title_text="Annualised total return", row=1, col=1)
    buttons = [
        {"label": name, "method": "update", "args": [{"visible": flags}]}
        for name, flags in visible.items()
    ]
    # The buttons get their own row under the title so narrow screens don't overlap them.
    menu = {
        "type": "buttons",
        "direction": "right",
        "x": 0.0,
        "xanchor": "left",
        "y": 1.13,
        "yanchor": "bottom",
        "buttons": buttons,
    }
    figure = _style(figure, title)
    figure.update_layout(updatemenus=[menu], height=520, margin={"t": 130})
    return figure


# Loss red through neutral grey to gain blue, the same roles as the static figures.
DIVERGING = [[0.0, LOSS], [0.5, "#f0f0f0"], [1.0, SERIES_COLORS["total"]]]


def return_heatmap_explorer(grid: pd.DataFrame, limit: float, title: str) -> go.Figure:
    """Year x month heatmap of returns; hover shows the exact month."""
    text = [[f"{m} {y}" for m in grid.columns] for y in grid.index]
    figure = go.Figure(
        go.Heatmap(
            z=grid.T.to_numpy(dtype=float),
            x=grid.index,
            y=list(grid.columns),
            customdata=np.array(text, dtype=object).T,
            colorscale=DIVERGING,
            zmid=0.0,
            zmin=-limit,
            zmax=limit,
            colorbar={"tickformat": ".0%", "title": {"text": "Return"}},
            hovertemplate="%{customdata}: %{z:.1%}<extra></extra>",
        )
    )
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(showgrid=False)
    figure.update_layout(height=460)
    return _style(figure, title)


def stability_explorer(
    tables: dict[str, pd.DataFrame],
    columns: dict[str, list[str]],
    units: dict[str, tuple[float, str]],
    title: str,
) -> go.Figure:
    """Bucket-minus-rest differences by sub-period, one heatmap per calendar effect.

    Buttons switch between effects. ``units`` gives each effect's display
    scale and label, e.g. (100, "points") or (10_000, "bp a day").
    """
    figure = go.Figure()
    names = list(tables)
    for name in names:
        table = tables[name]
        scale, unit = units[name]
        values = table[columns[name]].to_numpy(dtype=float) * scale
        limit = float(np.nanmax(np.abs(values)))
        figure.add_trace(
            go.Heatmap(
                z=values,
                x=[c.replace("full_sample", "All years") for c in columns[name]],
                y=list(table.index),
                colorscale=DIVERGING,
                zmid=0.0,
                zmin=-limit,
                zmax=limit,
                text=np.round(values, 1),
                texttemplate="%{text}",
                colorbar={"title": {"text": unit}},
                hovertemplate=("%{y}, %{x}: %{z:.2f} " + unit + " vs the rest<extra></extra>"),
                visible=name == names[0],
            )
        )
    buttons = [
        {
            "label": name,
            "method": "update",
            "args": [{"visible": [other == name for other in names]}],
        }
        for name in names
    ]
    menu = {
        "type": "buttons",
        "direction": "right",
        "x": 0.0,
        "xanchor": "left",
        "y": 1.04,
        "yanchor": "bottom",
        "buttons": buttons,
    }
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(showgrid=False, side="bottom")
    figure.update_layout(updatemenus=[menu], height=560, margin={"t": 130})
    return _style(figure, title)


def bucket_strip_explorer(
    values: pd.Series, buckets: np.ndarray, order: list[str], title: str
) -> go.Figure:
    """Each observation per bucket with its date on hover (used for the election cycle)."""
    figure = go.Figure()
    rng = np.random.default_rng(7)
    dates = pd.DatetimeIndex(values.index)
    for x, name in enumerate(order):
        inside = buckets == name
        group = values[inside]
        figure.add_trace(
            go.Scatter(
                x=x + rng.uniform(-0.2, 0.2, len(group)),
                y=group,
                mode="markers",
                marker={"color": SERIES_COLORS["total"], "size": 9, "opacity": 0.65},
                customdata=dates[inside].year,
                hovertemplate="%{customdata}: %{y:.1%}<extra></extra>",
                name=name,
                showlegend=False,
            )
        )
        figure.add_shape(
            type="line",
            x0=x - 0.3,
            x1=x + 0.3,
            y0=group.mean(),
            y1=group.mean(),
            line={"color": TEXT, "width": 3},
        )
    figure.update_xaxes(tickvals=list(range(len(order))), ticktext=order)
    figure.update_yaxes(tickformat=".0%", zeroline=True, zerolinecolor=TEXT_MUTED)
    figure.update_layout(height=480)
    return _style(figure, title)


def save_html(figure: go.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(path, include_plotlyjs="cdn", full_html=True)
    return path


def regime_explorer(
    levels: pd.Series, labels: pd.Series, recessions: pd.DataFrame, title: str
) -> go.Figure:
    """Real total-return index (log) with recessions shaded; hover shows the regime."""
    regime = labels.reindex(levels.index).fillna("not classified")
    figure = go.Figure(
        go.Scatter(
            x=levels.index,
            y=levels,
            mode="lines",
            line={"color": SERIES_COLORS["real"], "width": 1.6},
            customdata=regime,
            hovertemplate="%{x|%b %Y}<br>index %{y:,.0f}<br>%{customdata}<extra></extra>",
            name=SERIES_LABELS["real"],
        )
    )
    for first, last in zip(recessions["start"], recessions["end"], strict=True):
        figure.add_vrect(
            x0=first, x1=last, fillcolor=GRID, opacity=0.8, line_width=0, layer="below"
        )
    figure.update_yaxes(type="log", dtick=1, title_text="Real total-return index (log)")
    figure.update_layout(height=480, showlegend=False)
    return _style(figure, title)


def scatter_explorer(panel: pd.DataFrame, y: str, columns: dict[str, str], title: str) -> go.Figure:
    """Calendar-year return against one economic measure at a time; buttons switch measure."""
    figure = go.Figure()
    names = list(columns)
    for column in names:
        pair = panel[[column, y]].dropna()
        figure.add_trace(
            go.Scatter(
                x=pair[column],
                y=pair[y],
                mode="markers",
                marker={"color": SERIES_COLORS["total"], "size": 8, "opacity": 0.7},
                customdata=pair.index,
                hovertemplate=(
                    "%{customdata}<br>" + columns[column] + ": %{x:.1f}<br>"
                    "real return %{y:.1%}<extra></extra>"
                ),
                visible=column == names[0],
                showlegend=False,
            )
        )
    buttons = [
        {
            "label": columns[column],
            "method": "update",
            "args": [
                {"visible": [other == column for other in names]},
                {"xaxis": {"title": {"text": columns[column]}}},
            ],
        }
        for column in names
    ]
    menu = {
        "type": "dropdown",
        "x": 0.0,
        "xanchor": "left",
        "y": 1.06,
        "yanchor": "bottom",
        "buttons": buttons,
    }
    figure.update_xaxes(title_text=columns[names[0]])
    figure.update_yaxes(
        tickformat=".0%", zeroline=True, zerolinecolor=TEXT_MUTED, title_text="Real return"
    )
    figure.update_layout(updatemenus=[menu], height=520, margin={"t": 130})
    return _style(figure, title)


def event_paths_explorer(paths: pd.DataFrame, title: str) -> go.Figure:
    """Each event's path, hover for its name; the median drawn on top."""
    change = paths - 1
    figure = go.Figure()
    for name in change.columns:
        figure.add_trace(
            go.Scatter(
                x=change.index,
                y=change[name],
                mode="lines",
                line={"color": "#b3b3b3", "width": 1.2},
                name=name,
                hovertemplate=name + ", month %{x}: %{y:+.1%}<extra></extra>",
            )
        )
    median = change.median(axis=1)
    figure.add_trace(
        go.Scatter(
            x=median.index,
            y=median,
            mode="lines",
            line={"color": SERIES_COLORS["total"], "width": 3},
            name="median",
            hovertemplate="median, month %{x}: %{y:+.1%}<extra></extra>",
        )
    )
    figure.add_vline(x=0, line_color=TEXT_MUTED, line_width=1)
    figure.update_xaxes(title_text="Months from the start of the recession", dtick=6)
    figure.update_yaxes(
        tickformat=".0%",
        zeroline=True,
        zerolinecolor=TEXT_MUTED,
        title_text="Change in total-return index",
    )
    figure.update_layout(height=500, showlegend=False)
    return _style(figure, title)


FORECAST_LINES = {
    "base_rate": TEXT_MUTED,
    "logistic": SERIES_COLORS["total"],
    "linear": SERIES_COLORS["total"],
    "boosting": SERIES_COLORS["real"],
    "garch": SERIES_COLORS["price"],
    "realized": TEXT,
}


def probability_explorer(
    predictions: pd.DataFrame, models: list[str], detail: str | None, title: str
) -> go.Figure:
    """Forecast probabilities by month; hover shows the forecasts and what happened.

    ``detail`` names a column with the realised quantity behind the label
    (for drawdowns, the worst fall over the next 12 months); None leaves it out.
    """
    happened = predictions["outcome"].map({1.0: "yes", 0.0: "no"}).fillna("not known yet")
    if detail is None:
        worst = pd.Series("", index=predictions.index)
        detail_line = ""
    else:
        worst = predictions[detail].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
        detail_line = "<br>worst fall: %{customdata[1]}"
    figure = go.Figure()
    for name in ["base_rate", *models]:
        figure.add_trace(
            go.Scatter(
                x=predictions.index,
                y=predictions[name],
                mode="lines",
                name=name.replace("_", " "),
                line={"color": FORECAST_LINES[name], "width": 1.0 if name == "base_rate" else 1.5},
                customdata=np.stack([happened, worst], axis=1),
                hovertemplate=(
                    "%{x|%b %Y}: %{y:.0%}<br>happened: %{customdata[0]}"
                    + detail_line
                    + "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_yaxes(range=[0, 1], tickformat=".0%", title_text="Forecast probability")
    figure.update_layout(height=460, hovermode="x unified")
    return _style(figure, title)


def volatility_explorer(predictions: pd.DataFrame, forecasts: list[str], title: str) -> go.Figure:
    """Realised volatility and forecasts by month, log scale."""
    figure = go.Figure()
    for name in ["realized", *forecasts]:
        figure.add_trace(
            go.Scatter(
                x=predictions.index,
                y=predictions[name],
                mode="lines",
                name="realised" if name == "realized" else name,
                line={"color": FORECAST_LINES[name], "width": 0.8 if name == "realized" else 1.5},
                hovertemplate="%{x|%b %Y}: %{y:.1%}<extra>%{fullData.name}</extra>",
            )
        )
    figure.update_yaxes(type="log", tickformat=".0%", title_text="Annualised volatility (log)")
    figure.update_layout(height=460, hovermode="x unified")
    return _style(figure, title)


def strategy_explorer(levels: pd.DataFrame, colors: dict[str, str], title: str) -> go.Figure:
    """Growth of $1 per strategy, log scale; click legend entries to compare a few."""
    figure = go.Figure()
    for name in levels.columns:
        figure.add_trace(
            go.Scatter(
                x=levels.index,
                y=levels[name],
                mode="lines",
                name=name,
                line={"color": colors[name], "width": 2.0 if name == "buy and hold" else 1.2},
                hovertemplate="%{x|%b %Y}: $%{y:,.2f}<extra>%{fullData.name}</extra>",
            )
        )
    figure.update_yaxes(type="log", tickprefix="$", title_text="Value of $1 (log scale)")
    figure.update_layout(height=520, legend={"orientation": "v", "x": 1.01, "y": 1.0})
    return _style(figure, title)


def ratio_explorer(table: pd.DataFrame, title: str, ylabel: str) -> go.Figure:
    """Challenger / lump-sum wealth by start month, with both values on hover."""
    figure = go.Figure(
        go.Scatter(
            x=table.index,
            y=table["ratio"],
            mode="lines",
            line={"color": TEXT, "width": 1.0},
            customdata=np.stack([table.iloc[:, 0], table.iloc[:, 1]], axis=1),
            hovertemplate=(
                "start %{x|%b %Y}<br>ratio %{y:.3f}<br>lump sum x%{customdata[0]:.2f}"
                "<br>alternative x%{customdata[1]:.2f}<extra></extra>"
            ),
        )
    )
    figure.add_hline(y=1.0, line_color=TEXT_MUTED, line_width=1)
    figure.update_yaxes(title_text=ylabel)
    figure.update_layout(height=440, showlegend=False)
    return _style(figure, title)


# ---------------------------------------------------------------------------
# Dashboard figures (M8). Each takes a precomputed table and only draws it.
# ---------------------------------------------------------------------------


def growth_explorer(
    levels: pd.DataFrame, start: pd.Timestamp, amount: float, title: str
) -> go.Figure:
    """Value of ``amount`` invested at ``start``, one line per index column, log scale.

    ``levels`` holds index levels (columns named like ``SERIES_LABELS`` keys);
    each is rebased to its first value on or after ``start``.
    """
    window = levels.loc[start:].dropna(how="all")
    figure = go.Figure()
    for name in window.columns:
        series = window[name].dropna()
        if series.empty:
            continue
        value = amount * series / series.iloc[0]
        figure.add_trace(
            go.Scatter(
                x=value.index,
                y=value,
                mode="lines",
                name=SERIES_LABELS.get(name, name),
                line={"color": SERIES_COLORS.get(name, TEXT), "width": 1.8},
                hovertemplate="%{x|%b %Y}: $%{y:,.0f}<extra>%{fullData.name}</extra>",
            )
        )
    figure.update_yaxes(
        type="log", dtick=1, tickprefix="$", tickformat=",.0f", title_text="Value (log)"
    )
    figure.update_layout(height=480, hovermode="x unified")
    return _style(figure, title)


def annual_bars(values: pd.Series, title: str, ylabel: str) -> go.Figure:
    """One bar per year, gains blue and losses red."""
    figure = go.Figure(
        go.Bar(
            x=values.index,
            y=values,
            marker_color=np.where(values >= 0, SERIES_COLORS["total"], LOSS).tolist(),
            hovertemplate="%{x}: %{y:.1%}<extra></extra>",
        )
    )
    figure.update_yaxes(tickformat=".0%", title_text=ylabel, zeroline=True)
    figure.update_layout(height=420, showlegend=False, bargap=0.15)
    return _style(figure, title)


def horizon_ranges(table: pd.DataFrame, title: str) -> go.Figure:
    """Annualised return by holding period: 10th-90th percentile bar, median, worst and best.

    ``table`` is an M2 horizons table (``horizon_years``, ``p10``, ``median``,
    ``p90``, ``worst``, ``best``, ``share_positive``).
    """
    labels = [f"{h:g} yr" for h in table["horizon_years"]]
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=labels,
            y=table["p90"] - table["p10"],
            base=table["p10"],
            marker_color="rgba(37, 125, 224, 0.30)",
            name="10th to 90th percentile",
            customdata=np.column_stack([table["p10"], table["p90"], table["share_positive"]]),
            hovertemplate=(
                "%{x}: 80% of periods between %{customdata[0]:.1%} and %{customdata[1]:.1%}"
                "<br>positive in %{customdata[2]:.0%} of periods<extra></extra>"
            ),
        )
    )
    for column, symbol, color, name in (
        ("median", "line-ew-open", TEXT, "median"),
        ("worst", "triangle-down", LOSS, "worst"),
        ("best", "triangle-up", SERIES_COLORS["total"], "best"),
    ):
        figure.add_trace(
            go.Scatter(
                x=labels,
                y=table[column],
                mode="markers",
                name=name,
                marker={
                    "symbol": symbol,
                    "size": 14 if column == "median" else 9,
                    "color": color,
                    "line": {"width": 3 if column == "median" else 0, "color": color},
                },
                hovertemplate="%{x} " + name + ": %{y:.1%} a year<extra></extra>",
            )
        )
    figure.add_hline(y=0, line_color=TEXT_MUTED, line_width=1)
    figure.update_yaxes(tickformat=".0%", title_text="Annualised return")
    figure.update_layout(height=460)
    return _style(figure, title)


def bucket_bars(
    values: pd.Series, flagged: pd.Series, title: str, ylabel: str, tickformat: str = ".1%"
) -> go.Figure:
    """Average per bucket; ``flagged`` buckets (e.g. significant after adjustment) drawn dark."""
    colors = np.where(flagged.reindex(values.index).fillna(False), TEXT, "#b3b3b3")
    figure = go.Figure(
        go.Bar(
            x=[str(i) for i in values.index],
            y=values,
            marker_color=colors.tolist(),
            hovertemplate="%{x}: %{y:" + tickformat + "}<extra></extra>",
        )
    )
    figure.update_yaxes(tickformat=tickformat, title_text=ylabel, zeroline=True)
    figure.update_layout(height=400, showlegend=False)
    return _style(figure, title)


def calibration_explorer(table: pd.DataFrame, title: str) -> go.Figure:
    """Observed rate against mean forecast per bin, one line per forecast; diagonal = perfect.

    ``table`` has columns ``forecast``, ``mean_forecast``, ``observed_rate``, ``months``.
    """
    figure = go.Figure()
    low = float(min(table["mean_forecast"].min(), table["observed_rate"].min()))
    high = float(max(table["mean_forecast"].max(), table["observed_rate"].max()))
    figure.add_trace(
        go.Scatter(
            x=[low, high],
            y=[low, high],
            mode="lines",
            line={"color": GRID, "width": 2, "dash": "dash"},
            name="perfectly calibrated",
            hoverinfo="skip",
        )
    )
    for name, group in table.groupby("forecast", sort=False):
        figure.add_trace(
            go.Scatter(
                x=group["mean_forecast"],
                y=group["observed_rate"],
                mode="lines+markers",
                name=str(name).replace("_", " "),
                line={"color": FORECAST_LINES.get(str(name), TEXT), "width": 1.6},
                customdata=group["months"],
                hovertemplate=(
                    "forecast %{x:.0%} -> happened %{y:.0%}<br>%{customdata} months"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_xaxes(tickformat=".0%", title_text="Average forecast in the bin")
    figure.update_yaxes(tickformat=".0%", title_text="Share of months it happened")
    figure.update_layout(height=440)
    return _style(figure, title)


def risk_return_explorer(grid: pd.DataFrame, colors: dict[str, str], title: str) -> go.Figure:
    """Volatility against CAGR, one marker per strategy, coloured by family.

    ``grid`` holds one row per strategy (one cost level) with the M7 grid columns.
    """
    figure = go.Figure()
    for family, group in grid.groupby("family", sort=False):
        figure.add_trace(
            go.Scatter(
                x=group["volatility"],
                y=group["cagr"],
                mode="markers",
                name=str(family),
                marker={
                    "color": colors.get(str(family), TEXT),
                    "size": np.where(group["headline"], 14, 9).tolist(),
                    "line": {"color": "white", "width": 1},
                },
                customdata=np.column_stack(
                    [
                        group["strategy"],
                        group["sharpe"],
                        group["max_drawdown"],
                        group["time_in_market"],
                    ]
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>CAGR %{y:.1%}, volatility %{x:.1%}"
                    "<br>Sharpe %{customdata[1]:.2f}, worst drawdown %{customdata[2]:.0%}"
                    "<br>invested %{customdata[3]:.0%} of the time<extra></extra>"
                ),
            )
        )
    figure.update_xaxes(tickformat=".0%", title_text="Annualised volatility")
    figure.update_yaxes(tickformat=".1%", title_text="CAGR")
    figure.update_layout(height=460)
    return _style(figure, title)
