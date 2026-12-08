"""Timing strategies (M7): moving averages, momentum, volatility targets vs buy and hold."""

from __future__ import annotations

import streamlit as st
from common import (
    SOURCE_FRED,
    SOURCE_YAHOO,
    chart,
    footer,
    guarded,
    header,
    how_to_read,
    result,
    table,
)

from marketlens.backtest.studies import BASE_COST_BPS
from marketlens.viz import interactive
from marketlens.viz.static import FAMILY_COLORS

METRIC_PERCENT = ["cagr", "real_cagr", "volatility", "max_drawdown", "worst_12m", "time_in_market"]
METRIC_DECIMALS = {
    "sharpe": 3,
    "sortino": 3,
    "trades_per_year": 2,
    "turnover_per_year": 2,
    "final_wealth": 0,
}


def body() -> None:
    header(
        "Timing strategies",
        "Did moving-average, momentum or volatility-targeting rules beat simply buying and "
        "holding the S&P 500, after trading costs?",
        "Every rule decides at a day's close and trades at the next close; cash earns the "
        "T-bill rate. No rule earned more than buy-and-hold since 1934. Several cut the worst "
        "falls, but the best risk-adjusted result does not survive allowing for the number "
        "of variants tried.",
    )

    grid = result("m7", "grid")
    families = dict(zip(grid["strategy"], grid["family"], strict=False))
    costs = sorted(grid["cost_bps"].unique())
    cost = st.select_slider(
        "Trading cost per unit of turnover (basis points)",
        costs,
        value=BASE_COST_BPS if BASE_COST_BPS in costs else costs[0],
    )
    at_cost = grid[grid["cost_bps"] == cost]

    st.subheader("Growth of $1")
    wealth = result("m7", "monthly_wealth")
    headline = at_cost.loc[at_cost["headline"], "strategy"].tolist()
    chosen = st.multiselect("Strategies", list(wealth.columns), default=headline)
    if chosen:
        colors = {name: FAMILY_COLORS[families[name]] for name in chosen}
        chart(
            interactive.strategy_explorer(
                wealth[chosen],
                colors,
                f"Growth of $1, {wealth.index[0]:%b %Y} to {wealth.index[-1]:%b %Y}",
            )
        )
    how_to_read(
        f"This chart is at the base cost of {BASE_COST_BPS:g} bp; the cost slider changes "
        "the tables and the risk-return chart below. Click legend entries to hide lines."
    )

    st.subheader(f"Risk and return at {cost:g} bp")
    chart(
        interactive.risk_return_explorer(
            at_cost, FAMILY_COLORS, "Each rule's volatility and return"
        )
    )
    how_to_read("Larger markers are each family's headline setting, chosen before testing.")
    show_all = st.toggle("Show every variant", value=False)
    rows = at_cost if show_all else at_cost[at_cost["headline"]]
    table(
        rows.drop(columns=["headline", "cost_bps"]).set_index("strategy"),
        percent=METRIC_PERCENT,
        decimals=METRIC_DECIMALS,
    )

    st.subheader("Is any edge more than luck?")
    table(
        result("m7", "versus_buy_and_hold"),
        percent=["return_difference"],
        decimals={
            c: 3
            for c in [
                "sharpe_difference",
                "difference_low",
                "difference_high",
                "difference_p",
                "difference_p_adjusted",
            ]
        },
    )
    deflated = result("m7", "deflated_sharpe").iloc[0]
    cols = st.columns(3)
    cols[0].metric("Best variant", deflated["best_variant"])
    cols[1].metric("Variants tried", int(deflated["variants_tried"]))
    cols[2].metric(
        "Deflated Sharpe ratio",
        f"{deflated['deflated_sharpe']:.2f}",
        help="Probability the best Sharpe ratio beats what the best of this many "
        "random variants would show. 0.95 is the usual bar.",
    )
    how_to_read(
        "Sharpe differences against buy-and-hold with 90% block-bootstrap intervals; p-values "
        "adjusted across all variants."
    )

    st.subheader("By decade, recession and regime")
    table(result("m7", "by_decade"), percent=list(result("m7", "by_decade").columns))
    how_to_read("Annual return per decade.")
    left, right = st.columns(2)
    with left:
        table(
            result("m7", "by_recession"),
            percent=["annual_mean", "annual_volatility", "time_in_market"],
            index=False,
        )
    with right:
        table(
            result("m7", "by_regime"),
            percent=["annual_mean", "annual_volatility", "time_in_market"],
            index=False,
        )

    st.subheader("Trading the M6 forecasts (1975 onward)")
    table(result("m7", "forecast_summary"), percent=METRIC_PERCENT, decimals=METRIC_DECIMALS)
    table(
        result("m7", "forecast_versus_buy_and_hold"),
        percent=["return_difference"],
        decimals={
            c: 3
            for c in [
                "sharpe_difference",
                "difference_low",
                "difference_high",
                "difference_p",
                "difference_p_adjusted",
            ]
        },
    )

    footer(
        caveats=[
            "Historical simulations before taxes and fund fees. Switching in a taxable account "
            "would realise gains that buy-and-hold defers.",
            "Rules were chosen from well-known published versions, but the published versions "
            "were themselves found on overlapping history.",
            "Cash earns the 3-month T-bill; there is no leverage and no shorting.",
            "Not a recommendation to use or avoid any rule.",
        ],
        sources=[SOURCE_YAHOO, SOURCE_FRED, "Tables: `data/results/m7/`"],
        findings="M7_backtesting.md",
    )


guarded(body)
