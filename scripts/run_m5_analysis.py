"""Milestone 5: the stock market and the economy.

    uv run python scripts/run_m5_analysis.py

Reads data/processed/ and writes:
    reports/findings/m5_tables.md          every table quoted in the findings report
    reports/figures/m5_*.png               static figures
    reports/figures/interactive/m5_*.html  interactive versions (plotly.js from CDN)
    data/results/m5/                       the same tables, unformatted (Parquet + CSV)
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from marketlens import markdown as md  # noqa: E402
from marketlens.analytics import macro_effects as me  # noqa: E402
from marketlens.analytics.macro import REGIME_NAMES, episodes  # noqa: E402
from marketlens.config import Paths  # noqa: E402
from marketlens.data import ProcessedData, load_processed  # noqa: E402
from marketlens.viz import interactive, static  # noqa: E402

log = logging.getLogger("m5")

SCATTER_DRIVERS = {
    "inflation": "Inflation that year (%)",
    "gdp_growth": "Real GDP growth that year (%)",
    "unemployment_change": "Change in unemployment rate (points)",
    "treasury_10y_change": "Change in 10-year yield (points)",
}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = Paths.default()
    data = load_processed(paths)
    results_dir = paths.root / "data" / "results" / "m5"
    results_dir.mkdir(parents=True, exist_ok=True)

    annual = me.annual_panel(data)
    monthly = me.monthly_panel(data)
    tables: dict[str, pd.DataFrame] = {
        "annual_panel": annual,
        "annual_correlations": me.annual_correlations(annual),
        "inflation_bands": me.inflation_bands(annual),
    }
    labels, thresholds = {}, {}
    for growth in me.REGIME_GROWTH:
        labels[growth], thresholds[growth] = me.regimes(monthly, growth)
        tables[f"regimes_{growth}"] = me.regime_table(monthly, labels[growth])
    tables["regime_thresholds"] = pd.DataFrame(thresholds).T.rename_axis("growth measure")
    tables["regime_labels"] = pd.DataFrame(labels)
    realtime, agreement = me.realtime_regimes(data, monthly)
    tables["regimes_realtime"] = realtime
    tables["recessions"] = me.recession_table(data)
    tables["recession_months"] = me.recession_months(monthly)
    tables["recession_paths"] = me.recession_paths(data)
    tables["rate_direction"] = me.rate_direction(data, monthly)
    tables["yield_curve_inversions"] = me.yield_curve_inversions(data)
    tables["stock_bond_decades"], rolling = me.stock_bond(data, monthly)
    tables["stock_bond_rolling"] = rolling.to_frame()
    vix = me.vix_monthly(data)
    tables["vix_forecast"], tables["vix_bands"] = me.vix_summary(vix)
    tables["predictive"], _ = me.predictive_regressions(data)

    for name, frame in tables.items():
        # An unnamed 0..n row number carries no information, so leave it out of the CSV.
        keep_index = frame.index.name is not None or not isinstance(frame.index, pd.RangeIndex)
        frame.to_csv(results_dir / f"{name}.csv", index=keep_index)
        frame.rename(columns=str).to_parquet(results_dir / f"{name}.parquet")

    findings = paths.reports / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    (findings / "m5_tables.md").write_text(
        render_tables(tables, monthly, agreement, data.build["snapshot_id"])
    )
    write_figures(data, tables, monthly, labels, rolling, vix, paths.reports / "figures")
    log.info("Wrote tables, figures and interactive figures")


def render_tables(
    tables: dict[str, pd.DataFrame], monthly: pd.DataFrame, agreement: float, snapshot_id: str
) -> str:
    pct1, sgn1 = md.pct(1), md.pct(1, signed=True)
    p, n2, n0 = md.num(3), md.num(2), md.num(0)
    day = md.date("%Y-%m")

    def regimes(name: str) -> str:
        return md.table(
            tables[name],
            {
                "share_of_time": pct1,
                "annual_mean_nominal": sgn1,
                "annual_mean_real": sgn1,
                "annual_mean_real_se": pct1,
                "real_difference_vs_rest": sgn1,
                "real_difference_p": p,
                "real_difference_p_adjusted": p,
                "real_hit_rate": pct1,
                "annual_volatility": pct1,
                "median_realized_volatility": pct1,
            },
        )

    def groups(name: str) -> str:
        return md.table(
            tables[name],
            {
                "share_of_time": pct1,
                "annual_mean": sgn1,
                "annual_mean_se": pct1,
                "annual_volatility": pct1,
                "hit_rate": pct1,
                "difference_vs_rest": sgn1,
                "difference_p": p,
                "difference_p_adjusted": p,
                "median_realized_volatility": pct1,
            },
        )

    thresholds = tables["regime_thresholds"]
    predictive = tables["predictive"].copy()
    predictive["horizon_months"] = predictive["horizon_months"].astype(int)
    first, last = monthly.index[0], monthly.index[-1]

    sections = [
        "# Milestone 5 tables",
        "",
        f"Generated by `scripts/run_m5_analysis.py` from processed snapshot `{snapshot_id}`. "
        "Do not edit by hand.",
        "",
        f"- **Market returns:** monthly total returns, {first:%b %Y} to {last:%b %Y}; real "
        "returns deflated by CPI-U; calendar-year returns for the annual tables.",
        "- **Contemporaneous tables (§1-3, §5-7)** date each economic value by the period it "
        "describes. They show what happened together, not what could have been known.",
        "- **Real-time tables (§4, §6a, §9)** use each value only from the month it was "
        "published (CPI and unemployment one month late, GDP two months after the quarter).",
        "- **p-values** come from HAC (Newey-West) standard errors wherever observations "
        "overlap or regimes persist. Annual means are monthly means times 12.",
        "",
        "## 1. Calendar-year returns and the same year's economy",
        "",
        "Correlation of each year's return with that year's inflation, growth, or change in "
        "rates and unemployment (December to December).",
        "",
        md.table(
            tables["annual_correlations"],
            {
                "first_year": str,
                **dict.fromkeys(["pearson_real", "spearman_real", "pearson_nominal"], n2),
                **dict.fromkeys(["pearson_real_p", "spearman_real_p", "pearson_nominal_p"], p),
            },
        ),
        "",
        "## 2. Returns by the year's inflation",
        "",
        md.table(
            tables["inflation_bands"],
            {
                "mean_total": sgn1,
                "mean_real": sgn1,
                "median_real": sgn1,
                "share_real_negative": pct1,
                "worst_real": sgn1,
            },
        ),
        "",
        "## 3. Economic regimes (hindsight)",
        "",
        "Inflation (CPI-U, year over year) and growth split at their medians over the sample "
        "shown. These medians are only known after the fact.",
        "",
        md.table(thresholds, {"inflation": n2, "growth": n2}),
        "",
        "### 3a. Growth measured by real GDP, 1948 onward (primary)",
        "",
        "Each quarter's GDP growth is assigned to all three of its months. `annual_mean_real_se`"
        " is the HAC standard error of the annualised mean. `real_difference_p_adjusted`: "
        "Benjamini-Hochberg across the four regimes.",
        "",
        regimes("regimes_gdp"),
        "",
        "### 3b. Growth measured by industrial production, 1928 onward (longer history)",
        "",
        regimes("regimes_ip"),
        "",
        "## 4. Regimes in real time",
        "",
        "Inflation and GDP growth as published, each split at the median of everything "
        "published so far (at least ten years). The table describes the real return in the "
        f"**following** month. The real-time label matched the hindsight label (§3a) in "
        f"{agreement:.0%} of months.",
        "",
        groups("regimes_realtime"),
        "",
        "## 5. Recessions",
        "",
        "NBER recessions since 1928. NBER announces these dates months after the fact, so they "
        "are descriptive only. `return_during`: total return from the month-end before the "
        "first recession month to the last. `market_peak`: highest month-end in the two years "
        "before. `market_low`: lowest month-end from the month before to a year after the end; "
        "`low_months_from_end` is negative when the low came first. `decline_to_low`: peak to "
        "low, total-return basis.",
        "",
        md.table(
            tables["recessions"],
            {
                "start": day,
                "end": day,
                "return_during": sgn1,
                "real_return_during": sgn1,
                "market_peak": day,
                "market_low": day,
                "decline_to_low": sgn1,
            },
            index=False,
        ),
        "",
        "Real monthly returns in recession and expansion months:",
        "",
        groups("recession_months"),
        "",
        "## 6. Interest rates",
        "",
        "### 6a. Next month's real return after the fed funds rate rose or fell",
        "",
        "Direction over the previous 12 months, using a band of 0.5 points; known at the "
        "time. `difference_p_adjusted`: Benjamini-Hochberg across the three groups.",
        "",
        groups("rate_direction"),
        "",
        "### 6b. Yield-curve inversions (10-year minus 3-month below zero)",
        "",
        "`next_recession`: an NBER recession starting within 24 months of the first inverted "
        "month. `real_return_next_12m`: real total return over the following 12 months.",
        "",
        md.table(
            tables["yield_curve_inversions"],
            {
                "first_month": day,
                "next_recession": day,
                "months_to_recession": n0,
                "real_return_next_12m": sgn1,
            },
            index=False,
        ),
        "",
        "## 7. Stock returns and changes in the 10-year Treasury yield",
        "",
        "Correlation of each month's total return with that month's change in the yield. "
        "Negative: stocks tended to fall when yields rose.",
        "",
        md.table(
            tables["stock_bond_decades"],
            {"pearson": n2, "pearson_p": p, "spearman": n2, "spearman_p": p},
        ),
        "",
        "## 8. VIX and market volatility (1990 onward)",
        "",
        "Month-end VIX against realised volatility of daily returns in the following month "
        "(annualised, %). `slope`, `slope_p`, `r_squared`: realised = a + b x VIX, HAC errors.",
        "",
        md.table(
            tables["vix_forecast"],
            {
                "months": n0,
                "mean_vix": md.num(1),
                "mean_realized_next_month": md.num(1),
                "share_vix_above_realized": pct1,
                "correlation": n2,
                "slope": n2,
                "slope_p": p,
                "r_squared": n2,
            },
            index=False,
        ),
        "",
        "What followed each level of VIX. 12-month excess returns overlap, and the 33 months "
        "at 30 or above cluster in a handful of episodes (1990, 1997-98, 2001-03, 2008-09, "
        "2010-11, 2020-22).",
        "",
        md.table(
            tables["vix_bands"],
            {
                "mean_realized_next_month": md.num(1),
                "mean_excess_next_12m": sgn1,
                "share_excess_next_12m_positive": pct1,
            },
        ),
        "",
        "## 9. Do published economic data predict returns?",
        "",
        "Excess log return over T-bills (in %) over the next 1 or 12 months, regressed on each "
        "value as published. `slope`: change in that return per one-unit change in the "
        "predictor. `slope_p`: HAC errors (lags 1.5 x horizon); `slope_p_nonoverlapping`: the "
        "same regression on one observation per year. `oos_r2`: out-of-sample R-squared "
        "against the historical mean, expanding window, first forecast after 20 years of "
        "completed outcomes. `clark_west_p`: one-sided test that the predictor beat the mean; "
        "`clark_west_p_adjusted`: Benjamini-Hochberg across all 18 rows.",
        "",
        md.table(
            predictive,
            {
                "first_month": day,
                "oos_first_month": day,
                "slope": md.num(3),
                "slope_p": p,
                "r_squared": p,
                "slope_p_nonoverlapping": p,
                "oos_r2": md.pct(2, signed=True),
                "clark_west_p": p,
                "clark_west_p_adjusted": p,
            },
            index=False,
        ),
        "",
    ]
    return "\n".join(sections)


def write_figures(
    data: ProcessedData,
    tables: dict[str, pd.DataFrame],
    monthly: pd.DataFrame,
    labels: dict[str, pd.Series],
    rolling: pd.Series,
    vix: pd.DataFrame,
    directory: Path,
) -> None:
    levels = data.monthly["real_tr_index"].reindex(monthly.index).dropna()
    recessions = episodes(monthly["recession"].fillna(0))
    gdp_labels = labels["gdp"]
    spells = {name: episodes((gdp_labels == name).astype(int)) for name in REGIME_NAMES}
    gdp_levels = levels.loc[gdp_labels.index[0] :]
    gdp_recessions = recessions[recessions["end"] >= gdp_levels.index[0]]
    static.save(
        static.regime_timeline(
            gdp_levels,
            spells,
            gdp_recessions,
            "Economic regimes and the real stock market, 1948 onward",
            "Regimes split CPI inflation and real GDP growth at their 1948-2026 medians "
            "(hindsight). Top: real total-return index.",
        ),
        directory / "m5_regime_timeline.png",
    )
    static.save(
        static.group_comparison(
            {
                "Real GDP growth, 1948 onward": tables["regimes_gdp"],
                "Industrial production, 1928 onward": tables["regimes_ip"],
            },
            REGIME_NAMES,
            "Returns and volatility by economic regime",
            "Whiskers: 90% interval for the mean, from HAC standard errors. Volatility: "
            "standard deviation of monthly real returns, annualised.",
        ),
        directory / "m5_regime_returns.png",
    )
    annual = tables["annual_panel"]
    bands = me.inflation_band_labels(annual["inflation"])
    static.save(
        static.bucket_strip(
            annual["real_return"],
            bands.to_numpy(),
            me.INFLATION_BANDS[1],
            "Calendar-year real return by that year's inflation, 1928-2025",
            "One dot per year. Inflation is CPI-U, December to December.",
        ),
        directory / "m5_inflation_bands.png",
    )
    static.save(
        static.scatter_grid(
            annual,
            "real_return",
            SCATTER_DRIVERS,
            "Each year's real return against that year's economy",
            "One dot per year from 1928 (GDP from 1948, unemployment 1949, 10-year yield "
            "1954). Line: least squares. Correlation, not causation.",
        ),
        directory / "m5_macro_scatter.png",
    )
    paths = tables["recession_paths"]
    static.save(
        static.event_paths(
            paths,
            ["1929-09", "1973-12", "2008-01", "2020-03"],
            "The stock market around the 15 recessions since 1929",
            "Total-return index relative to the month-end before each recession began. "
            "Recession dates are NBER's, announced months later.",
        ),
        directory / "m5_recession_paths.png",
    )
    static.save(
        static.correlation_line(
            rolling,
            "Stocks and bond yields: rolling five-year correlation",
            "Monthly total return against the month's change in the 10-year yield, previous "
            "60 months. Below zero: stocks fell when yields rose.",
        ),
        directory / "m5_stock_bond_correlation.png",
    )
    static.save(
        static.vix_vs_realized(
            vix,
            "VIX against the volatility that followed",
            "One dot per month since 1990. Below the line: VIX overstated the next "
            "month's volatility.",
        ),
        directory / "m5_vix_vs_realized.png",
    )
    static.save(
        static.oos_r2_dots(
            tables["predictive"],
            "How well published economic data forecast excess returns",
            "Out-of-sample R-squared against the historical average, expanding window. Below "
            "zero: the forecast did worse than ignoring the predictor.",
        ),
        directory / "m5_oos_r2.png",
    )

    html = directory / "interactive"
    interactive.save_html(
        interactive.regime_explorer(
            gdp_levels,
            gdp_labels,
            gdp_recessions,
            "Real stock market, recessions and economic regimes",
        ),
        html / "m5_regimes.html",
    )
    interactive.save_html(
        interactive.scatter_explorer(
            annual, "real_return", SCATTER_DRIVERS, "Each year's real return and its economy"
        ),
        html / "m5_macro_scatter.html",
    )
    interactive.save_html(
        interactive.event_paths_explorer(
            paths, "Total-return index around each recession since 1929"
        ),
        html / "m5_recession_paths.html",
    )


if __name__ == "__main__":
    main()
