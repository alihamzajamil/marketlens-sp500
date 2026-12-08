"""Returns and risk (M2): decades, calendar years, holding periods, extremes."""

from __future__ import annotations

import streamlit as st
from common import (
    SOURCE_SHILLER,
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

BASES = {"total": "Total return", "real": "Real total return", "price": "Price return"}


def body() -> None:
    header(
        "Returns and risk",
        "How much did the S&P 500 return, how much did that vary, and how much did holding "
        "longer help?",
        "Dividends added three to four points a year to the price return, and inflation took "
        "a similar amount away. Holding longer narrowed the range of outcomes a great deal, "
        "but long windows overlap, so there are far fewer independent observations than "
        "windows.",
    )

    st.subheader("Calendar-year returns")
    years = result("m2", "calendar_years").set_index("year")
    left, right = st.columns([1, 3])
    basis = left.radio("Return", list(BASES), format_func=BASES.get, key="year_basis")
    span = right.slider(
        "Years", int(years.index.min()), int(years.index.max()), (1928, int(years.index.max()))
    )
    shown = years.loc[span[0] : span[1], basis]
    chart(interactive.annual_bars(shown, f"{BASES[basis]} by calendar year", BASES[basis]))
    cols = st.columns(4)
    cols[0].metric("Years shown", len(shown))
    cols[1].metric("Years with a gain", f"{(shown > 0).mean():.0%}")
    cols[2].metric("Best", f"{shown.max():.1%}", help=f"{shown.idxmax()}")
    cols[3].metric("Worst", f"{shown.min():.1%}", help=f"{shown.idxmin()}")

    st.subheader("Holding periods")
    choice = st.radio(
        "Measure",
        ["horizons_total", "horizons_real"],
        format_func={"horizons_total": "Total return", "horizons_real": "Real total return"}.get,
        horizontal=True,
    )
    horizons = result("m2", choice)
    chart(interactive.horizon_ranges(horizons, "Annualised return over every rolling window"))
    how_to_read(
        "Each bar spans the 10th to 90th percentile of annualised returns over all monthly "
        "start dates since 1928. 'Independent windows' counts non-overlapping periods: the "
        "interval on the share of positive periods uses that, not the window count."
    )
    table(
        horizons,
        percent=[
            "worst",
            "p10",
            "median",
            "mean",
            "p90",
            "best",
            "share_positive",
            "share_positive_ci_low",
            "share_positive_ci_high",
        ],
        labels={
            "horizon_years": "years",
            "share_positive_ci_low": "positive, 90% CI low",
            "share_positive_ci_high": "positive, 90% CI high",
        },
        index=False,
    )

    st.subheader("By decade")
    decades = result("m2", "decades")
    table(
        decades.drop(columns=["basis"]),
        percent=[
            "price_cagr",
            "total_cagr",
            "real_cagr",
            "inflation",
            "dividend_contribution",
            "volatility",
            "max_drawdown",
            "best_year",
            "worst_year",
        ],
        index=False,
    )
    how_to_read(
        "Decades before the 1920s use Shiller's monthly averages; incomplete decades are "
        "marked complete = False."
    )

    st.subheader("Extremes")
    left, middle, right = st.columns(3)
    with left:
        st.markdown("**Days (price)**")
        table(result("m2", "extreme_days"), percent=["best", "worst"], index=False)
    with middle:
        st.markdown("**Months (total return)**")
        table(result("m2", "extreme_months"), percent=["best", "worst"], index=False)
    with right:
        st.markdown("**Years (real total return)**")
        table(result("m2", "extreme_years_real"), percent=["best", "worst"], index=False)
    table(
        result("m2", "frequency"),
        percent=["share_positive", "average_gain", "average_loss"],
        index=False,
    )

    footer(
        caveats=[
            "Rolling windows overlap: 1,000 monthly 20-year windows contain only a handful of "
            "independent 20-year periods, so the 'always positive' results rest on little data.",
            "Returns are fat-tailed: volatility understates how bad the worst periods were.",
            "Best and worst days include the four flagged suspect closes of 1935-1961.",
        ],
        sources=[SOURCE_YAHOO, SOURCE_SHILLER, "Tables: `data/results/m2/`"],
        findings="M2_historical_performance.md",
    )


guarded(body)
