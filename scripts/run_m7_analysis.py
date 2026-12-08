"""Milestone 7: simple trading rules and ways of investing a lump sum, backtested.

    uv run python scripts/run_m7_analysis.py

Reads data/processed/ and the M6 out-of-sample forecasts in data/results/m6/
(run scripts/run_m6_analysis.py first), and writes:
    reports/findings/m7_tables.md          every table quoted in the findings report
    reports/figures/m7_*.png               static figures
    reports/figures/interactive/m7_*.html  interactive versions (plotly.js from CDN)
    data/results/m7/                       the same tables, unformatted (Parquet + CSV)

Takes under a minute, most of it in the day-by-day backtests of the grid.
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from marketlens import markdown as md  # noqa: E402
from marketlens.analytics import macro_effects as me  # noqa: E402
from marketlens.analytics.macro import REGIME_NAMES  # noqa: E402
from marketlens.backtest import studies as st  # noqa: E402
from marketlens.config import Paths  # noqa: E402
from marketlens.data import load_processed  # noqa: E402
from marketlens.viz import interactive, static  # noqa: E402

log = logging.getLogger("m7")


def short_label(family: str, setting: str) -> str:
    """'moving average (daily)', '200 days' -> '200-day average', and so on."""
    number = setting.split()[0]
    if family == "moving average (daily)":
        return f"{number}-day average"
    if family == "moving average (monthly)":
        return f"{number}-month average"
    if family == "momentum":
        return f"{number}-month momentum"
    return f"{setting} volatility target"


VARIANTS = st.rule_variants()
LABELS = {st.BUY_AND_HOLD: st.BUY_AND_HOLD} | {
    v.name: short_label(v.family, v.setting) for v in VARIANTS
}
FAMILIES = {st.BUY_AND_HOLD: st.BUY_AND_HOLD} | {LABELS[v.name]: v.family for v in VARIANTS}
HEADLINE = [st.BUY_AND_HOLD, *(LABELS[v.name] for v in VARIANTS if v.headline)]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = Paths.default()
    data = load_processed(paths)
    results_dir = paths.root / "data" / "results" / "m7"
    results_dir.mkdir(parents=True, exist_ok=True)
    m6_dir = paths.root / "data" / "results" / "m6"

    mkt = st.market(data)
    log.info("Backtesting %d rule variants at %d cost levels", len(VARIANTS), len(st.COSTS_BPS))
    result = st.grid(mkt)
    monthly = {LABELS[k]: v for k, v in result.monthly.items()}
    weights = {LABELS[k]: v for k, v in result.weights.items()}
    summary = result.summary.assign(strategy=result.summary["strategy"].map(LABELS))

    log.info("Bootstrapping Sharpe ratio differences")
    versus = st.against_buy_and_hold(monthly, mkt.monthly_risk_free)
    deflated = st.deflated_best(monthly, mkt.monthly_risk_free)

    recession = data.macro["nber_recession"].map({0: "expansion", 1: "recession"})
    regime_labels, _ = me.regimes(me.monthly_panel(data), "gdp")

    log.info("Forecast-driven rules")
    up = pd.read_parquet(m6_dir / "predictions_up.parquet")
    drawdown = pd.read_parquet(m6_dir / "predictions_drawdown.parquet")
    forecast_summary, _, forecast_versus = st.forecast_rules(mkt, up, drawdown)
    forecast_summary = forecast_summary.rename(index=LABELS)
    forecast_versus = forecast_versus.rename(index=LABELS)

    log.info("Lump sum, instalments and waiting for a dip")
    instalments, instalment_detail = st.instalment_study(mkt)
    dips, dip_detail = st.dip_study(mkt)

    tables: dict[str, pd.DataFrame] = {
        "grid": summary,
        "versus_buy_and_hold": versus.rename(index=LABELS).rename_axis("strategy"),
        "deflated_sharpe": deflated,
        "by_decade": st.by_decade(monthly, HEADLINE),
        "by_recession": st.by_state(
            monthly, weights, HEADLINE, recession, ["expansion", "recession"]
        ),
        "by_regime": st.by_state(monthly, weights, HEADLINE, regime_labels, REGIME_NAMES),
        "forecast_summary": forecast_summary.rename_axis("strategy"),
        "forecast_versus_buy_and_hold": forecast_versus.rename_axis("strategy"),
        "instalments": instalments,
        "instalments_detail": instalment_detail,
        "dips": dips,
        "dips_detail": dip_detail,
        "monthly_wealth": pd.DataFrame(monthly).rename_axis("month"),
    }
    for name, frame in tables.items():
        # An unnamed 0..n row number carries no information, so leave it out of the CSV.
        keep_index = frame.index.name is not None or not isinstance(frame.index, pd.RangeIndex)
        frame.to_csv(results_dir / f"{name}.csv", index=keep_index)
        frame.rename(columns=str).to_parquet(results_dir / f"{name}.parquet")

    findings = paths.reports / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    (findings / "m7_tables.md").write_text(render_tables(tables, data.build["snapshot_id"]))
    write_figures(tables, paths.reports / "figures")
    log.info("Wrote tables, figures and interactive figures")


def base_cost(grid: pd.DataFrame) -> pd.DataFrame:
    return grid[grid["cost_bps"] == st.BASE_COST_BPS].drop(columns="cost_bps")


def render_tables(tables: dict[str, pd.DataFrame], snapshot: str) -> str:
    pct1, sgn1, pct0 = md.pct(1), md.pct(1, signed=True), md.pct(0)
    n3, n2, n1, n0 = md.num(3), md.num(2), md.num(1), md.num(0)
    month = md.date("%Y-%m")
    performance = {
        "cagr": pct1,
        "real_cagr": pct1,
        "volatility": pct1,
        "sharpe": n3,
        "sortino": n3,
        "max_drawdown": pct1,
        "worst_12m": pct1,
        "time_in_market": pct0,
        "trades_per_year": n1,
        "turnover_per_year": n2,
        "final_wealth": n0,
    }
    versus = {
        "sharpe_difference": md.num(3),
        "difference_low": n3,
        "difference_high": n3,
        "difference_p": n3,
        "difference_p_adjusted": n3,
        "return_difference": sgn1,
    }
    comparison = {
        "starts": n0,
        "first_start": month,
        "last_start": month,
        "share_lump_sum_ahead": pct1,
        "median_ratio": n3,
        "mean_ratio": n3,
        "ratio_p10": n3,
        "ratio_p90": n3,
    }
    grid = tables["grid"]
    costs = grid.pivot_table(index="strategy", columns="cost_bps", values="cagr")
    costs = costs.reindex(grid["strategy"].drop_duplicates())
    costs.columns = [f"{c:g} bps" for c in costs.columns]
    state = {
        "months": n0,
        "annual_mean": pct1,
        "annual_volatility": pct1,
        "time_in_market": pct0,
    }
    dips = tables["dips"]
    first = tables["monthly_wealth"].index

    sections = [
        "# Milestone 7 tables",
        "",
        f"Generated by `scripts/run_m7_analysis.py` from processed snapshot `{snapshot}`. "
        "Do not edit by hand.",
        "",
        f"- **Period:** from the close of {first[0]:%d %B %Y} to the close of "
        f"{first[-1]:%d %B %Y}, daily. Signals are taken at a close and traded at the "
        "next close. No shorting, no leverage; money out of the market earns the 3-month "
        "T-bill rate.",
        "- **Returns** are total returns (dividends reinvested) before taxes and fund "
        "fees. **Costs** are charged on the value traded, in basis points; the base case "
        f"is {st.BASE_COST_BPS:g} bps.",
        "- **Statistics** are computed from month-end wealth. Sharpe and Sortino use the "
        "T-bill return as the risk-free rate. Real CAGR uses CPI-U.",
        "- **Headline settings** (marked `headline`) were fixed before any result was "
        "seen: the conventional 200-day and 10-month averages, 12-month momentum and a 15% "
        "volatility target. Every other setting is reported as well.",
        "",
        "## 1. Every rule at the base cost",
        "",
        md.table(base_cost(grid), performance, index=False),
        "",
        "## 2. Compound annual return by cost per trade",
        "",
        md.table(costs, dict.fromkeys(costs.columns, pct1)),
        "",
        "## 3. Sharpe ratio against buy-and-hold",
        "",
        "Sharpe(rule) minus Sharpe(buy-and-hold) over the same months, base cost. "
        "Interval: 90%, circular block bootstrap with 12-month blocks. `difference_p` is "
        "the two-sided bootstrap p-value; `difference_p_adjusted` is Benjamini-Hochberg "
        "across all variants. `return_difference` is the average monthly return gap, "
        "annualised (12 x mean).",
        "",
        md.table(tables["versus_buy_and_hold"], versus),
        "",
        "## 4. Deflated Sharpe ratio of the best variant",
        "",
        "The best variant is picked after the fact by Sharpe ratio. The hurdle is "
        "buy-and-hold's Sharpe ratio plus the highest Sharpe ratio expected by luck from "
        "this many variants, given how much they differ (Bailey and Lopez de Prado, 2014). "
        "`deflated_sharpe` is the probability that the best variant's true Sharpe ratio is "
        "above buy-and-hold's; 0.95 would be the usual bar.",
        "",
        md.table(
            tables["deflated_sharpe"],
            {
                "buy_and_hold_sharpe": n3,
                "observed_sharpe_annual": n3,
                "hurdle_annual": n3,
                "deflated_sharpe": n2,
            },
            index=False,
        ),
        "",
        "## 5. Compound annual return by decade (headline settings)",
        "",
        "The 1930s start in February 1934; the 2020s end at the last complete month.",
        "",
        md.table(tables["by_decade"], dict.fromkeys(tables["by_decade"].columns, pct1)),
        "",
        "## 6. Recessions and expansions (NBER, hindsight dating)",
        "",
        "`annual_mean` is 12 x the average monthly return in those months, so states of "
        "different length can be compared. `time_in_market` is the average equity weight.",
        "",
        md.table(tables["by_recession"], state, index=False),
        "",
        "## 7. Economic regimes (M5: inflation and real GDP growth above or below their "
        "medians, 1948 onward, hindsight)",
        "",
        md.table(tables["by_regime"], state, index=False),
        "",
        "## 8. Rules driven by the M6 forecasts, January 1975 onward",
        "",
        "`up model`: in the market when the forecast chance of beating T-bills next month "
        "is above 50%. `drawdown model`: out of the market when the forecast chance of a "
        "10% fall within 12 months is above the training base rate. Both use the logistic "
        "model's out-of-sample forecasts, refitted each January. Headline rules and "
        "buy-and-hold are shown over the same months.",
        "",
        md.table(tables["forecast_summary"], performance),
        "",
        md.table(tables["forecast_versus_buy_and_hold"], versus),
        "",
        "## 9. Lump sum against monthly instalments",
        "",
        "From every month-end since January 1934: invest 1.0 at once, or in equal "
        "monthly parts with the rest in T-bills until bought. Both are valued at the end "
        "of the horizon. `median_ratio` is instalments / lump sum (below 1: the lump sum "
        "ended with more). Overlapping starts: these are not independent observations.",
        "",
        md.table(
            tables["instalments"],
            {"instalments": n0, "horizon_months": n0} | comparison,
            index=False,
        ),
        "",
        "## 10. Waiting for a dip",
        "",
        "From every month-end since January 1934: wait in T-bills until the market closes "
        "a given percentage below a reference high, then buy at the next close and hold; "
        "if no such fall comes within the horizon the money stays in T-bills. Compared "
        "with investing at once. `since start` measures the fall from the highest close "
        "since the investor began waiting; `all-time high` from the record of the "
        "total-return index, which until January 1945 means buying at once, since the "
        "index was still below its 1929 peak.",
        "",
        md.table(
            dips,
            {
                "dip": pct0,
                "horizon_months": n0,
                "share_never_bought": pct1,
                "median_days_waited": n0,
            }
            | comparison,
            index=False,
        ),
        "",
    ]
    return "\n".join(sections)


def write_figures(tables: dict[str, pd.DataFrame], directory: Path) -> None:
    interactive_dir = directory / "interactive"
    wealth = tables["monthly_wealth"]
    grid = tables["grid"]
    period = f"{wealth.index[0]:%b %Y} to {wealth.index[-1]:%b %Y}"

    static.save(
        static.strategy_growth(
            wealth[HEADLINE],
            FAMILIES,
            "Growth of $1: buy-and-hold and four timing rules",
            f"Total returns, {period}, {st.BASE_COST_BPS:g} bps per trade, before taxes. "
            "Out of the market, money earns T-bills. Signals traded at the next close.",
        ),
        directory / "m7_growth.png",
    )
    points = base_cost(grid).assign(
        headline=lambda f: f["headline"] | (f["strategy"] == st.BUY_AND_HOLD)
    )
    static.save(
        static.risk_return_grid(
            points,
            "max_drawdown",
            "cagr",
            "Worst peak-to-trough fall (month-end)",
            "Compound annual return",
            "Rules cut the worst fall; none earned more than buy-and-hold",
            f"Every setting tried, {period}, {st.BASE_COST_BPS:g} bps per trade. Large "
            "points: the conventional settings fixed in advance.",
        ),
        directory / "m7_risk_return.png",
    )
    cost_names = [*HEADLINE, "50-day average"]
    costs = grid.pivot_table(index="strategy", columns="cost_bps", values="cagr").reindex(
        cost_names
    )
    static.save(
        static.cost_lines(
            costs,
            FAMILIES,
            ["50-day average"],
            "Trading costs hurt fast rules most",
            f"Compound annual return, {period}. Index fund trades cost a few bps today; "
            "for most of the period they cost far more.",
        ),
        directory / "m7_costs.png",
    )
    decades = tables["by_decade"]
    gap = decades[HEADLINE[1:]].sub(decades[st.BUY_AND_HOLD], axis=0)
    static.save(
        static.stability_heatmap(
            gap,
            list(gap.columns),
            100,
            "+.1f",
            "Rule minus buy-and-hold, compound annual return by decade",
            "Percentage points a year. Blue: the rule did better; red: worse. "
            f"{st.BASE_COST_BPS:g} bps per trade.",
        ),
        directory / "m7_decades.png",
    )
    detail = tables["instalments_detail"]
    static.save(
        static.ratio_by_start(
            detail["ratio"],
            "Investing over 12 months against all at once, held 10 years",
            "Instalments / lump sum",
            "Each point is a start month. Below 1 (red): investing all at once ended with "
            "more. Waiting money earns T-bills.",
        ),
        directory / "m7_instalments.png",
    )
    dips = tables["dips"]
    static.save(
        static.dip_outcomes(
            dips[dips["fall_measured_from"] == "since start"],
            "The deeper the dip, the more often waiting lost",
            "Share of month-end starts since 1934 where investing at once ended with more. "
            "Waiting money earns T-bills.",
        ),
        directory / "m7_dips.png",
    )

    colors = {name: static.FAMILY_COLORS[FAMILIES[name]] for name in wealth.columns}
    interactive.save_html(
        interactive.strategy_explorer(
            wealth, colors, f"Growth of $1, every rule and setting ({period})"
        ),
        interactive_dir / "m7_growth.html",
    )
    interactive.save_html(
        interactive.ratio_explorer(
            detail,
            "12 monthly instalments against a lump sum, held 10 years (by start month)",
            "Instalments / lump sum",
        ),
        interactive_dir / "m7_instalments.html",
    )


if __name__ == "__main__":
    main()
