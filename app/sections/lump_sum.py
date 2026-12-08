"""Lump sum or instalments (M7): invest at once, spread it out, or wait for a dip?"""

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

from marketlens.viz import interactive

STUDY_PERCENT = ["share_lump_sum_ahead", "share_never_bought"]
STUDY_DECIMALS = {
    "median_ratio": 3,
    "mean_ratio": 3,
    "ratio_p10": 3,
    "ratio_p90": 3,
    "median_days_waited": 0,
}


def body() -> None:
    header(
        "Lump sum or instalments",
        "With a sum to invest, was it better to invest it all at once, spread it over "
        "several months, or hold cash until the market dipped?",
        "Each approach starts in every month from 1934 and is compared at the same end date; "
        "money waiting to be invested earns the T-bill rate. A ratio above 1 means the "
        "alternative ended ahead of investing at once.",
    )

    st.subheader("Instalments")
    instalments = result("m7", "instalments")
    left, right = st.columns(2)
    count = left.selectbox(
        "Number of monthly instalments", sorted(instalments["instalments"].unique()), index=1
    )
    horizons = sorted(instalments["horizon_months"].unique())
    horizon = right.selectbox(
        "Compared after",
        horizons,
        index=horizons.index(120) if 120 in horizons else 0,
        format_func=lambda m: f"{m // 12} years",
    )
    row = instalments[
        (instalments["instalments"] == count) & (instalments["horizon_months"] == horizon)
    ]
    if row.empty:
        st.info("That combination was not run (instalments must finish within the horizon).")
    else:
        r = row.iloc[0]
        cols = st.columns(3)
        cols[0].metric("Lump sum ahead", f"{r['share_lump_sum_ahead']:.0%} of start months")
        cols[1].metric("Median instalments / lump sum", f"{r['median_ratio']:.3f}")
        cols[2].metric("Start months compared", int(r["starts"]))
    table(instalments, percent=STUDY_PERCENT, decimals=STUDY_DECIMALS, index=False)
    chart(
        interactive.ratio_explorer(
            result("m7", "instalments_detail"),
            "12 monthly instalments against a lump sum, held 10 years (by start month)",
            "Instalments / lump sum",
        )
    )
    how_to_read(
        "Instalments came out ahead when a fall followed soon after the start; most of the "
        "time the market rose while the waiting money sat in T-bills."
    )

    st.subheader("Waiting for a dip")
    dips = result("m7", "dips")
    left, right = st.columns(2)
    measured = left.radio(
        "Dip measured from", sorted(dips["fall_measured_from"].unique()), horizontal=True
    )
    dip_horizon = right.radio(
        "Compared after",
        sorted(dips["horizon_months"].unique()),
        format_func=lambda m: f"{m // 12} years",
        horizontal=True,
    )
    shown = dips[(dips["fall_measured_from"] == measured) & (dips["horizon_months"] == dip_horizon)]
    table(
        shown.drop(columns=["fall_measured_from", "horizon_months"]),
        percent=["dip", *STUDY_PERCENT],
        decimals=STUDY_DECIMALS,
        index=False,
    )
    how_to_read(
        "The money stays in T-bills until the index falls by the dip size, then is invested "
        "at once; 'never bought' counts starts where the dip never came within the horizon."
    )
    chart(
        interactive.ratio_explorer(
            result("m7", "dips_detail"),
            "Waiting for a 10% fall since the start against a lump sum, held 10 years",
            "Dip strategy / lump sum",
        )
    )

    footer(
        caveats=[
            "Before taxes and costs; one index; US history only.",
            "Start months overlap heavily, so the shares are not independent observations.",
            "Investing at once won most often because stocks usually beat T-bills; it also "
            "exposed the whole sum to a fall straight after investing.",
            "Not a recommendation: the right choice also depends on how a fall right after "
            "investing would affect you.",
        ],
        sources=[SOURCE_YAHOO, SOURCE_FRED, "Tables: `data/results/m7/`"],
        findings="M7_backtesting.md",
    )


guarded(body)
