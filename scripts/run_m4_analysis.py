"""Milestone 4: seasonality and calendar effects.

    uv run python scripts/run_m4_analysis.py

Reads data/processed/ and writes:
    reports/findings/m4_tables.md          every table quoted in the findings report
    reports/figures/m4_*.png               static figures and heatmaps
    reports/figures/interactive/m4_*.html  interactive versions (plotly.js from CDN)
    data/results/m4/                       the same tables, unformatted (Parquet + CSV)
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from marketlens import markdown as md  # noqa: E402
from marketlens.analytics import calendar_effects as ce  # noqa: E402
from marketlens.config import Paths  # noqa: E402
from marketlens.data import load_processed  # noqa: E402
from marketlens.viz import interactive, static  # noqa: E402

log = logging.getLogger("m4")

# Display units: monthly, quarterly and annual effects in percentage points;
# daily effects in basis points, because a 0.1% daily effect prints as "0.1".
UNITS = {
    "month": (100, "percentage points"),
    "quarter": (100, "percentage points"),
    "cycle": (100, "percentage points"),
    "weekday": (10_000, "basis points a day"),
    "turn_of_month": (10_000, "basis points a day"),
}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = Paths.default()
    data = load_processed(paths)
    results_dir = paths.root / "data" / "results" / "m4"
    results_dir.mkdir(parents=True, exist_ok=True)

    fams = ce.families(data)
    tables: dict[str, pd.DataFrame] = {"power": ce.power_table(fams), "register": ce.register(fams)}
    for key, family in fams.items():
        tables[f"{key}_effects"] = ce.family_table(family)
        tables[f"{key}_stability"] = ce.stability_table(family)
    tables["month_frequencies"] = ce.month_frequencies(fams["month"])
    tables["month_early"] = ce.early_month_effects(data)
    tables["year_by_month"] = ce.year_by_month(fams["month"])
    volatility, volatility_kw_p = ce.volatility_by_month(data)
    tables["volatility_by_month"] = volatility

    for name, frame in tables.items():
        frame.to_csv(results_dir / f"{name}.csv")
        frame.rename(columns=str).to_parquet(results_dir / f"{name}.parquet")

    findings = paths.reports / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    (findings / "m4_tables.md").write_text(
        render_tables(tables, fams, volatility_kw_p, data.build["snapshot_id"])
    )
    write_figures(tables, fams, paths.reports / "figures")
    log.info("Wrote tables, heatmaps and interactive figures")


def render_tables(
    tables: dict[str, pd.DataFrame],
    fams: dict[str, ce.Family],
    volatility_kw_p: float,
    snapshot_id: str,
) -> str:
    pct1, pct2 = md.pct(1), md.pct(2)
    p = md.num(3)

    def effects(key: str) -> str:
        scale, unit = UNITS[key]
        frame = tables[f"{key}_effects"].copy()
        for column in ("mean", "median", "std", "difference_vs_rest"):
            frame[column] = frame[column] * scale
        decimals = 2 if scale == 100 else 1
        return f"Mean, median, standard deviation and difference in {unit}.\n\n" + md.table(
            frame[
                [
                    "count",
                    "mean",
                    "median",
                    "std",
                    "hit_rate",
                    "difference_vs_rest",
                    "welch_p",
                    "welch_p_adjusted",
                    "rank_p",
                    "hit_rate_p",
                    "hit_rate_p_adjusted",
                ]
            ],
            {
                "count": md.num(0),
                **dict.fromkeys(["mean", "median", "std", "difference_vs_rest"], md.num(decimals)),
                "hit_rate": pct1,
                **dict.fromkeys(
                    [
                        "welch_p",
                        "welch_p_adjusted",
                        "rank_p",
                        "hit_rate_p",
                        "hit_rate_p_adjusted",
                    ],
                    p,
                ),
            },
        )

    def stability(key: str) -> str:
        scale, unit = UNITS[key]
        frame = tables[f"{key}_stability"].copy()
        numeric = [c for c in frame.columns if c != "same_sign"]
        frame[numeric] = frame[numeric] * scale
        decimals = 2 if scale == 100 else 1
        return (
            f"Difference from the other buckets in each sub-period, in {unit}. `same_sign`: the "
            "difference has the full-sample sign in every sub-period.\n\n"
            + md.table(frame, dict.fromkeys(numeric, md.num(decimals)))
        )

    def sample(key: str) -> str:
        values = fams[key].returns
        first, last = values.index[0], values.index[-1]
        return f"{len(values):,} observations, {first:%Y-%m-%d} to {last:%Y-%m-%d}."

    register = tables["register"]
    significant = register[register["p_adjusted_all_tests"] < 0.05]

    sections = [
        "# Milestone 4 tables",
        "",
        f"Generated by `scripts/run_m4_analysis.py` from processed snapshot `{snapshot_id}`. "
        "Do not edit by hand.",
        "",
        "- **Month and quarter of year:** monthly total returns from month-end closes, 1928 "
        "onward. Real returns are not used: CPI-U is not seasonally adjusted and would add its "
        "own seasonal pattern.",
        "- **Day of week and turn of month:** daily price returns from 1953, after Saturday "
        "trading ended. Turn of month = the last trading day of a month and the first three of "
        "the next.",
        "- **Presidential cycle:** complete calendar-year total returns, 1928 onward.",
        "- Each bucket is compared with **all other buckets** (Welch t-test on the mean, "
        "Mann-Whitney rank test, binomial test on the share of positive returns). `_adjusted` "
        "p-values are Benjamini-Hochberg within the family; §8 and §9 also adjust across "
        "all tests.",
        "",
        "## 1. Power and overall tests",
        "",
        "`minimum_detectable_difference`: the smallest bucket-vs-rest difference in means a "
        "t-test on this sample would detect with 80% probability at the 5% level. "
        "`kruskal_wallis_p` tests whether all buckets share one distribution.",
        "",
        md.table(
            tables["power"],
            {
                "observations": md.num(0),
                "per_bucket": md.num(0),
                "std": pct2,
                "minimum_detectable_difference": pct2,
                "kruskal_wallis_p": md.num(4),
            },
        ),
        "",
        "## 2. Month of year",
        "",
        sample("month"),
        "",
        effects("month"),
        "",
        "### Bullish and bearish months",
        "",
        md.table(
            tables["month_frequencies"],
            {
                "months": md.num(0),
                **{c: pct1 for c in tables["month_frequencies"].columns if c != "months"},
            },
        ),
        "",
        "### Stability",
        "",
        stability("month"),
        "",
        "### Before 1928 (rough out-of-sample check)",
        "",
        "1871-1927, returns between Shiller's monthly *average* prices, so each month's return "
        "spans roughly the middle of the previous month to the middle of this one. Percentage "
        "points.",
        "",
        md.table(
            tables["month_early"][
                ["count", "mean", "difference_vs_rest", "welch_p", "welch_p_adjusted"]
            ].assign(
                mean=lambda f: f["mean"] * 100,
                difference_vs_rest=lambda f: f["difference_vs_rest"] * 100,
            ),
            {
                "count": md.num(0),
                "mean": md.num(2),
                "difference_vs_rest": md.num(2),
                "welch_p": p,
                "welch_p_adjusted": p,
            },
        ),
        "",
        "## 3. Quarter of year",
        "",
        sample("quarter"),
        "",
        effects("quarter"),
        "",
        stability("quarter"),
        "",
        "## 4. Day of week",
        "",
        sample("weekday"),
        "",
        effects("weekday"),
        "",
        stability("weekday"),
        "",
        "## 5. Turn of month",
        "",
        sample("turn_of_month"),
        "",
        effects("turn_of_month"),
        "",
        stability("turn_of_month"),
        "",
        "## 6. Presidential cycle",
        "",
        sample("cycle") + " Election years are those divisible by four.",
        "",
        effects("cycle"),
        "",
        stability("cycle"),
        "",
        "## 7. Seasonal volatility",
        "",
        "Realised volatility of daily price returns within each month (annualised), 1928 "
        "onward. `ratio_vs_rest`: typical volatility in the month relative to other months "
        "(from mean log volatility). Kruskal-Wallis across months: "
        f"p = {volatility_kw_p:.3f}.",
        "",
        md.table(
            tables["volatility_by_month"],
            {
                "months": md.num(0),
                "median": pct1,
                "mean": pct1,
                "p90": pct1,
                "ratio_vs_rest": md.num(2),
                "welch_p": p,
                "welch_p_adjusted": p,
            },
        ),
        "",
        "## 8. Results significant after adjusting across all tests",
        "",
        f"{len(significant)} of {len(register)} tests have an all-tests adjusted p-value below "
        "0.05.",
        "",
        md.table(
            significant[["family", "bucket", "test", "p", "p_adjusted_all_tests"]],
            {"p": md.num(4), "p_adjusted_all_tests": md.num(4)},
            index=False,
        ),
        "",
        "## 9. Register of every test",
        "",
        "Every test run in M4, interesting or not.",
        "",
        md.table(
            register,
            {"p": md.num(4), "p_adjusted_in_family": md.num(4), "p_adjusted_all_tests": md.num(4)},
            index=False,
        ),
        "",
    ]
    return "\n".join(sections)


def write_figures(
    tables: dict[str, pd.DataFrame], fams: dict[str, ce.Family], directory: Path
) -> None:
    month = fams["month"]
    grid = tables["year_by_month"]
    static.save(
        static.return_heatmap(
            grid,
            0.10,
            "Monthly total return, every month since 1928",
            "Colour clipped at +/-10%. Red: loss, blue: gain.",
        ),
        directory / "m4_monthly_heatmap.png",
    )
    static.save(
        static.bucket_means(
            tables["month_effects"],
            float(month.returns.mean()),
            100,
            "Mean monthly total return (%)",
            "Average return by calendar month, 1928 onward",
            "Dots: mean. Whiskers: 90% confidence interval. Labelled: significant after "
            "adjusting for 12 months tested.",
        ),
        directory / "m4_month_of_year.png",
    )
    for key, title in (
        ("month", "Month of year: difference from other months, by period (percentage points)"),
        ("weekday", "Day of week: difference from other days, by period (basis points a day)"),
        ("cycle", "Presidential cycle: difference from other years, by period (percentage points)"),
    ):
        stability = tables[f"{key}_stability"]
        scale, _ = UNITS[key]
        columns = [c for c in stability.columns if c != "same_sign"]
        static.save(
            static.stability_heatmap(
                stability,
                columns,
                scale,
                ".1f",
                title,
                "Blue: better than the other buckets in that period. Red: worse.",
            ),
            directory / f"m4_stability_{key}.png",
        )
    cycle = fams["cycle"]
    detectable = tables["power"].loc["Presidential cycle", "minimum_detectable_difference"]
    static.save(
        static.bucket_strip(
            cycle.returns,
            cycle.buckets,
            cycle.order,
            "Calendar-year total return by year of the presidential cycle",
            "One dot per year, 1928-2025. With about 24 years per bucket, only a gap of "
            f"around {detectable * 100:.0f} percentage points is reliably detectable.",
        ),
        directory / "m4_presidential_cycle.png",
    )
    static.save(
        static.volatility_by_month(
            tables["volatility_by_month"],
            "Realised volatility by calendar month, 1928 onward",
            "Volatility of daily price returns within each month, annualised.",
        ),
        directory / "m4_volatility_by_month.png",
    )

    html = directory / "interactive"
    interactive.save_html(
        interactive.return_heatmap_explorer(grid, 0.10, "Monthly total return since 1928"),
        html / "m4_monthly_heatmap.html",
    )
    names = {
        "month": "Month of year",
        "quarter": "Quarter",
        "weekday": "Day of week",
        "turn_of_month": "Turn of month",
        "cycle": "Presidential cycle",
    }
    stability_tables = {names[k]: tables[f"{k}_stability"] for k in names}
    interactive.save_html(
        interactive.stability_explorer(
            stability_tables,
            {n: [c for c in t.columns if c != "same_sign"] for n, t in stability_tables.items()},
            {names[k]: (scale, unit) for k, (scale, unit) in UNITS.items()},
            "Do calendar effects hold up across periods?",
        ),
        html / "m4_stability.html",
    )
    interactive.save_html(
        interactive.bucket_strip_explorer(
            cycle.returns,
            cycle.buckets,
            cycle.order,
            "Calendar-year return by presidential cycle year",
        ),
        html / "m4_presidential_cycle.html",
    )


if __name__ == "__main__":
    main()
