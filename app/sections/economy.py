"""The economy (M5): inflation, growth, recessions, rates, the yield curve and the VIX."""

from __future__ import annotations

import streamlit as st
from common import (
    SOURCE_CBOE,
    SOURCE_FRED,
    SOURCE_SHILLER,
    chart,
    footer,
    guarded,
    header,
    how_to_read,
    processed,
    result,
    table,
)

from marketlens.viz import interactive

MEASURES = {"gdp": "Real GDP growth (1948 onward)", "ip": "Industrial production (1928 onward)"}
SCATTER_DRIVERS = {
    "inflation": "Inflation that year (%)",
    "gdp_growth": "Real GDP growth that year (%)",
    "ip_growth": "Industrial production growth that year (%)",
    "unemployment_change": "Change in unemployment rate (points)",
    "treasury_10y_change": "Change in 10-year yield (points)",
}
REGIME_PERCENT = [
    "share_of_time",
    "annual_mean_nominal",
    "annual_mean_real",
    "annual_mean_real_se",
    "real_difference_vs_rest",
    "real_hit_rate",
    "annual_volatility",
    "median_realized_volatility",
]
STATE_PERCENT = [
    "share_of_time",
    "annual_mean",
    "annual_mean_se",
    "annual_volatility",
    "hit_rate",
    "difference_vs_rest",
    "median_realized_volatility",
]


def body() -> None:
    header(
        "The stock market and the economy",
        "How did US stocks behave under different inflation, growth, recession and "
        "interest-rate conditions, and did economic data help predict returns?",
        "**Every relationship here is an association, not a cause.** Stocks, inflation, rates "
        "and growth all respond to common forces, and several relationships changed sign over "
        "time. Macro data are aligned to the month they describe for description and to the "
        "month they were published for anything predictive.",
    )

    st.subheader("Economic regimes")
    measure = st.radio("Growth measure", list(MEASURES), format_func=MEASURES.get, horizontal=True)
    labels = result("m5", "regime_labels")[measure].dropna()
    levels = processed().monthly["real_tr_index"].loc[labels.index[0] : labels.index[-1]]
    recessions = result("m5", "recessions")
    recessions = recessions[recessions["end"] >= levels.index[0]]
    chart(
        interactive.regime_explorer(
            levels, labels, recessions, "Real stock market, recessions (grey) and regimes"
        )
    )
    thresholds = result("m5", "regime_thresholds").loc[measure]
    how_to_read(
        f"Regimes split inflation at {thresholds['inflation']:.1f}% and growth at "
        f"{thresholds['growth']:.1f}%, the full-sample medians, so they use hindsight. The "
        "real-time version below uses only data published at the time."
    )
    table(
        result("m5", f"regimes_{measure}"),
        percent=REGIME_PERCENT,
        decimals={"real_difference_p": 3, "real_difference_p_adjusted": 3},
    )
    with st.expander("Real-time regimes (only data available at the time)"):
        table(
            result("m5", "regimes_realtime"),
            percent=STATE_PERCENT,
            decimals={"difference_p": 3, "difference_p_adjusted": 3},
        )

    st.subheader("Each year and its economy")
    annual = result("m5", "annual_panel")
    drivers = {k: v for k, v in SCATTER_DRIVERS.items() if k in annual}
    chart(
        interactive.scatter_explorer(
            annual, "real_return", drivers, "Each year's real return against one economic measure"
        )
    )
    how_to_read("Use the dropdown to switch measure; hover a dot for its year.")
    table(
        result("m5", "annual_correlations"),
        decimals={
            c: 3
            for c in [
                "pearson_real",
                "pearson_real_p",
                "spearman_real",
                "spearman_real_p",
                "pearson_nominal",
                "pearson_nominal_p",
            ]
        },
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Inflation bands (calendar years)**")
        table(
            result("m5", "inflation_bands"),
            percent=["mean_total", "mean_real", "median_real", "share_real_negative", "worst_real"],
        )
    with right:
        st.markdown("**After a year of fed funds changes**")
        table(
            result("m5", "rate_direction"),
            percent=[
                "share_of_time",
                "annual_mean",
                "annual_mean_se",
                "annual_volatility",
                "hit_rate",
                "difference_vs_rest",
            ],
            decimals={"difference_p": 3, "difference_p_adjusted": 3},
        )

    st.subheader("Recessions")
    chart(
        interactive.event_paths_explorer(
            result("m5", "recession_paths"), "Total-return index around each recession since 1929"
        )
    )
    how_to_read("Month 0 is the NBER start of the recession; each line is rebased to 1 there.")
    table(result("m5", "recession_months"), percent=STATE_PERCENT, decimals={"difference_p": 3})
    table(
        result("m5", "recessions"),
        percent=["return_during", "real_return_during", "decline_to_low"],
        index=False,
    )

    st.subheader("Yield curve inversions")
    table(result("m5", "yield_curve_inversions"), percent=["real_return_next_12m"], index=False)
    how_to_read("10-year minus 3-month Treasury spread below zero at month-end, from 1955.")

    st.subheader("Did economic data predict next month's or next year's return?")
    predictive = result("m5", "predictive")
    horizon = st.radio(
        "Horizon",
        sorted(predictive["horizon_months"].unique()),
        format_func=lambda m: f"{m} month{'s' if m > 1 else ''}",
        horizontal=True,
    )
    table(
        predictive[predictive["horizon_months"] == horizon],
        percent=["r_squared", "oos_r2"],
        decimals={
            "slope": 3,
            "slope_p": 3,
            "slope_p_nonoverlapping": 3,
            "clark_west_p": 3,
            "clark_west_p_adjusted": 3,
        },
        index=False,
    )
    how_to_read(
        "Slopes use HAC (Newey-West) standard errors. Out-of-sample R² compares an expanding-"
        "window forecast with the historical mean; positive means the predictor helped. "
        "Clark-West p-values are adjusted for the number of predictors tried."
    )

    st.subheader("Stocks and bonds; the VIX")
    rolling = result("m5", "stock_bond_rolling")["correlation"]
    st.line_chart(rolling, height=260, y_label="5-year rolling correlation")
    how_to_read("Correlation of monthly stock returns with changes in the 10-year yield.")
    left, right = st.columns(2)
    with left:
        table(
            result("m5", "stock_bond_decades"),
            decimals={c: 3 for c in ["pearson", "pearson_p", "spearman", "spearman_p"]},
        )
    with right:
        table(
            result("m5", "vix_bands"),
            percent=["mean_excess_next_12m", "share_excess_next_12m_positive"],
            decimals={"mean_realized_next_month": 1},
        )
    table(
        result("m5", "vix_forecast"),
        percent=["share_vix_above_realized", "r_squared"],
        decimals={"mean_vix": 1, "mean_realized_next_month": 1, "correlation": 3, "slope": 3},
        index=False,
    )

    footer(
        caveats=[
            "Associations only: none of these relationships establishes cause.",
            "Regime thresholds are full-sample medians (hindsight); the real-time regimes are "
            "the honest comparison.",
            "High-inflation results come from only three episodes (1940s, 1970s, 2020s).",
            "Macro data are the latest revised vintage with publication lags, not first-release "
            "data (decision D7).",
        ],
        sources=[SOURCE_FRED, SOURCE_SHILLER, SOURCE_CBOE, "Tables: `data/results/m5/`"],
        findings="M5_macro.md",
    )


guarded(body)
