"""Milestone 3: crashes, recoveries and returns after declines.

    uv run python scripts/run_m3_analysis.py

Reads data/processed/ and writes:
    reports/findings/m3_tables.md          every table quoted in the findings report
    reports/figures/m3_*.png               static figures for the report
    reports/figures/interactive/m3_*.html  interactive versions (plotly.js from CDN)
    data/results/m3/                       the crash database and event lists (Parquet + CSV)
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from marketlens import markdown as md  # noqa: E402
from marketlens.analytics import crashes  # noqa: E402
from marketlens.analytics.events import further_decline  # noqa: E402
from marketlens.analytics.risk import drawdown  # noqa: E402
from marketlens.config import Paths  # noqa: E402
from marketlens.data import load_processed  # noqa: E402
from marketlens.quality.checks import find_isolated_reversals  # noqa: E402
from marketlens.viz import interactive, static  # noqa: E402

log = logging.getLogger("m3")

N_SHIFTS = 5000
BASES = {"new_high": "From the all-time high", "swing": "Swing declines"}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = Paths.default()
    data = load_processed(paths)
    results_dir = paths.root / "data" / "results" / "m3"
    results_dir.mkdir(parents=True, exist_ok=True)

    database = crashes.episode_database(data)
    suspects = find_isolated_reversals(data.daily["close"])
    events = {basis: crashes.threshold_events(data, basis) for basis in BASES}
    event_lists = {basis: crashes.event_list(data, events[basis], suspects) for basis in BASES}

    tables: dict[str, pd.DataFrame] = {
        "crash_database": database,
        "swings_10": crashes.swing_table(data, 0.10),
        "swings_20": crashes.swing_table(data, 0.20),
        "swings_30": crashes.swing_table(data, 0.30),
        "recovery_by_class": crashes.recovery_by_class(database),
        "episodes_by_decade": crashes.episodes_by_decade(database),
        "further_decline": further_decline(database["depth"], crashes.THRESHOLDS),
        "after_crossing": crashes.after_crossing(database, events["new_high"], data.daily["close"]),
    }
    for basis in BASES:
        tables[f"events_{basis}"] = event_lists[basis]
        for series in ("total", "real"):
            tables[f"after_{basis}_{series}"] = crashes.event_summary(
                data, events[basis], series, n_shifts=N_SHIFTS
            )
    swings_by_decade = tables["swings_20"].assign(
        decade=(tables["swings_20"]["peak"].dt.year // 10 * 10).astype(str) + "s"
    )
    tables["swings_20_by_decade"] = (
        pd.crosstab(swings_by_decade["decade"], swings_by_decade["depth_class"])
        .reindex(columns=["bear market", "severe bear market"], fill_value=0)
        .rename_axis(index="decade", columns=None)
    )

    for name, frame in tables.items():
        frame.to_csv(results_dir / f"{name}.csv")
        frame.to_parquet(results_dir / f"{name}.parquet")

    findings = paths.reports / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    series = crashes.daily_series(data)
    coverage = (
        pd.Timestamp(series["price"].index[0]),
        pd.Timestamp(series["price"].index[-1]),
        pd.Timestamp(series["real"].dropna().index[-1]),
    )
    (findings / "m3_tables.md").write_text(
        render_tables(tables, data.build["snapshot_id"], suspects, coverage)
    )
    write_figures(data.daily["close"], tables, paths.reports / "figures")
    log.info("Wrote tables, database, static and interactive figures")


def render_tables(
    tables: dict[str, pd.DataFrame],
    snapshot_id: str,
    suspects: pd.DatetimeIndex,
    coverage: tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp],
) -> str:
    pct1, sgn = md.pct(1), md.pct(1, signed=True)
    day, years = md.date(), md.num(1)
    database = tables["crash_database"]
    first, last, last_real = coverage

    episode_formats = {
        "peak": day,
        "trough": day,
        "recovery": day,
        "total_even": day,
        "real_even": day,
        "depth": pct1,
        "years_to_even_price": years,
        "years_to_even_total": years,
        "years_to_even_real": years,
    }
    episode_columns = [
        "peak",
        "trough",
        "depth",
        "recovery",
        "total_even",
        "real_even",
        "years_to_even_price",
        "years_to_even_total",
        "years_to_even_real",
    ]
    swing_formats = {"peak": day, "crossing": day, "trough": day, "end": day, "depth": pct1}
    swing_columns = ["peak", "crossing", "trough", "end", "depth", "depth_class"]
    summary_formats = {
        **dict.fromkeys(["mean", "median", "p10", "p90", "worst", "difference_vs_every_day"], sgn),
        "share_positive": pct1,
        "p_value": md.num(3),
    }
    event_formats = {
        "threshold": md.pct(0),
        "date": day,
        "drawdown_from_high": pct1,
        **{f"{s}_{h}y": sgn for s in ("total", "real") for h in crashes.HORIZONS},
    }

    def summary(name: str) -> str:
        frame = tables[name].reset_index()
        return md.table(frame, summary_formats, index=False)

    deep = database[database["depth"] <= -0.20]
    corrections = database[database["depth_class"] == "correction"]
    suspect_events = pd.concat(
        [tables[f"events_{basis}"].assign(basis=basis) for basis in BASES]
    ).query("suspect_date")
    ongoing = database[~database["price_recovered"]]

    sections = [
        "# Milestone 3 tables",
        "",
        f"Generated by `scripts/run_m3_analysis.py` from processed snapshot `{snapshot_id}`. "
        "Do not edit by hand.",
        "",
        "- Episodes are detected on the **daily price index** (`^GSPC` closes) from "
        f"{first:%Y-%m-%d} to {last:%Y-%m-%d}. Real (CPI-deflated) figures stop at "
        f"{last_real:%Y-%m-%d}, the last month with published CPI.",
        "- *Total* includes reinvested dividends. *Real* is total return deflated by CPI-U, "
        "using each day's calendar-month CPI. No fees or taxes.",
        "- **From the all-time high** episodes run from a record close to the first close back "
        "at that record. **Swing** declines run from a local peak to a trough and end once the "
        "index rebounds by the same percentage. Classes: pullback 5-10%, correction 10-20%, "
        "bear market 20-30%, severe bear market 30% or more.",
        "",
        "## 1. Episode counts",
        "",
        md.table(
            pd.DataFrame(
                {
                    "from the all-time high": database["depth_class"]
                    .value_counts()
                    .reindex(crashes.CLASS_ORDER, fill_value=0),
                }
            ).rename_axis("class")
        ),
        "",
        f"Swing declines: {len(tables['swings_10'])} of 10% or more, "
        f"{len(tables['swings_20'])} of 20% or more, {len(tables['swings_30'])} of 30% or more.",
        "",
        "## 2. Declines of 20% or more from an all-time high",
        "",
        "`*_even`: first date an investor who bought at the price peak was back to even, on the "
        "total-return index and after inflation. Searched only after the price trough. Years are "
        "measured from the peak; for an unrecovered episode they run to the end of the data.",
        "",
        md.table(deep[episode_columns], episode_formats),
        "",
        "## 3. Corrections (10-20%) from an all-time high",
        "",
        md.table(corrections[episode_columns], episode_formats),
        "",
        "## 4. Recovery by class",
        "",
        "Medians of years back to even are Kaplan-Meier estimates, which keep episodes that have "
        "not recovered as censored observations instead of dropping them.",
        "",
        md.table(
            tables["recovery_by_class"],
            {
                "median_depth": pct1,
                "median_months_to_trough": md.num(1),
                **{f"median_years_to_even_{s}": md.num(2) for s in ("price", "total", "real")},
                "longest_years_price": years,
            },
        ),
        "",
        "## 5. Episodes by decade of their peak",
        "",
        "From the all-time high. The 1930s and 1940s have none because the index stayed below "
        "its 1929 record until 1954; see the swing count below for those decades.",
        "",
        md.table(tables["episodes_by_decade"]),
        "",
        "Swing declines of 20% or more, by decade of their peak:",
        "",
        md.table(tables["swings_20_by_decade"]),
        "",
        "## 6. How far declines went",
        "",
        "Of the episodes (from the all-time high) that reached the decline in the row, the share "
        "that went on to reach each deeper level.",
        "",
        md.table(
            tables["further_decline"],
            {
                "episodes": md.num(0),
                **{c: pct1 for c in tables["further_decline"].columns if c != "episodes"},
            },
        ),
        "",
        "After the day a decline from the all-time high first crossed each threshold "
        "(hindsight, descriptive only): how much further the index fell, how long until the "
        "trough, and how long until the old high (Kaplan-Meier median).",
        "",
        md.table(
            tables["after_crossing"].rename(index=lambda t: f"{t:.0%}"),
            {
                "median_further_decline": pct1,
                "worst_further_decline": pct1,
                "share_crossing_was_the_low": pct1,
                "median_days_to_trough": md.num(0),
                "median_years_to_old_high": md.num(1),
            },
        ),
        "",
        "## 7. Swing declines of 20% or more",
        "",
        "`crossing` is the first close 20% below the swing peak: the day the decline was "
        "observable as a bear market. `end` is the close 20% above the trough.",
        "",
        md.table(tables["swings_20"][swing_columns], swing_formats),
        "",
        "## 8. Returns after a decline, from the all-time high",
        "",
        "Annualised forward return from the close of the day the decline first reached each "
        "threshold, against the forward return from every trading day over the same period. "
        "`p_value`: two-sided, from shifting the whole set of event dates by a random offset "
        f"({N_SHIFTS:,} shifts), which keeps the events' clustering intact. Only events with a "
        "complete forward window are counted.",
        "",
        "### Nominal total return",
        "",
        summary("after_new_high_total"),
        "",
        "### Real total return",
        "",
        summary("after_new_high_real"),
        "",
        "## 9. Returns after a decline, swing definition",
        "",
        "Many more events, because a new event needs only a rebound of the same size rather than "
        "a new record. Events cluster in volatile years.",
        "",
        "### Nominal total return",
        "",
        summary("after_swing_total"),
        "",
        "### Real total return",
        "",
        summary("after_swing_real"),
        "",
        "## 10. Events on suspect daily closes (D19)",
        "",
        f"Closes flagged by the quality check: {', '.join(f'{d:%Y-%m-%d}' for d in suspects)}. "
        "Events on one of these dates or the day after:",
        "",
        md.table(
            suspect_events[["basis", "threshold", "date", "drawdown_from_high", "total_1y"]],
            event_formats,
            index=False,
        )
        if len(suspect_events)
        else "None.",
        "",
        "## 11. Episodes still in progress",
        "",
        md.table(
            ongoing[["peak", "trough", "depth", "depth_class", "years_to_even_price"]],
            episode_formats,
        ),
        "",
        "## 12. Event lists",
        "",
        "### Declines of 20% or more from the all-time high",
        "",
        md.table(
            tables["events_new_high"].query("threshold >= 0.2"),
            event_formats,
            index=False,
        ),
        "",
    ]
    return "\n".join(sections)


def write_figures(close: pd.Series, tables: dict[str, pd.DataFrame], directory: Path) -> None:
    database = tables["crash_database"]
    deep = database[database["depth"] <= -0.20]
    everyday = tables["after_new_high_total"].xs("every day", level="after")

    underwater = drawdown(close)
    severe = database[database["depth_class"] == "severe bear market"]
    labelled = [(row.trough, f"{row.peak:%Y}") for row in severe.itertuples()]
    static.save(
        static.underwater(
            underwater,
            labelled,
            "S&P 500 price index: decline from its all-time high (daily)",
            "Price only, no dividends. Labels mark the trough of every decline of 30% or more.",
        ),
        directory / "m3_drawdown_price.png",
    )
    static.save(
        static.break_even_years(
            deep,
            "After a 20%+ decline: years until back to even",
            "Buying at the price peak. Price: index level only. Total return: dividends "
            "reinvested. Real: total return after inflation."
            + ("" if deep["real_recovered"].all() else " Hollow: not yet back to even."),
        ),
        directory / "m3_break_even_years.png",
    )
    static.save(
        static.returns_after_declines(
            tables["events_new_high"],
            everyday,
            "total",
            "Total return after the index first fell 5%, 10%, 20% and 30% below its record",
            "Dots: each event, from the close of the day the threshold was crossed. Dark tick: "
            "median. Grey band and line: 10th-90th percentile and median from every trading day.",
        ),
        directory / "m3_returns_after_declines.png",
    )

    html = directory / "interactive"
    interactive.save_html(
        interactive.drawdown_explorer(
            close, database, "S&P 500 declines from an all-time high, 1928 onward"
        ),
        html / "m3_drawdown_explorer.html",
    )
    interactive.save_html(
        interactive.break_even_explorer(deep, "Years until back to even after a 20%+ decline"),
        html / "m3_break_even.html",
    )
    interactive.save_html(
        interactive.returns_after_declines_explorer(
            {label: tables[f"events_{basis}"] for basis, label in BASES.items()},
            everyday,
            "Total return after a decline, by threshold and horizon",
        ),
        html / "m3_returns_after_declines.html",
    )


if __name__ == "__main__":
    main()
