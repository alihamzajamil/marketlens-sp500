"""Overview: the long-run record in one screen, and how the dashboard is built."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from common import (
    SOURCE_CBOE,
    SOURCE_FRED,
    SOURCE_SHILLER,
    SOURCE_YAHOO,
    chart,
    footer,
    guarded,
    header,
    how_to_read,
    processed,
    result,
)

from marketlens.config import PROJECT_ROOT
from marketlens.viz import interactive

BASES = {"total": "With dividends reinvested", "real": "After inflation", "price": "Price only"}


def body() -> None:
    header(
        "MarketLens: a century of the S&P 500",
        "What has the US stock market actually delivered, how bad did it get, and does any "
        "of it help an investor decide what to do?",
        "Each section in the sidebar answers one question with tables precomputed by the "
        "research scripts. Start here for the long-run record; the other sections go into "
        "risk, crashes, the calendar, the economy, forecasting models and investing rules.",
    )

    headline = result("m2", "headline_primary").set_index("Unnamed: 0")
    drawdowns = result("m2", "drawdowns")
    cols = st.columns(4)
    cols[0].metric("Total return a year", f"{headline.loc['CAGR', 'total']:.1%}")
    cols[1].metric("After inflation", f"{headline.loc['CAGR', 'real']:.1%}")
    cols[2].metric("Price only", f"{headline.loc['CAGR', 'price']:.1%}")
    cols[3].metric("Worst fall (total return)", f"{drawdowns.loc[1, 'depth']:.0%}")
    st.caption(
        "Compound annual rates from December 1927 to the last month with published CPI. "
        "Worst fall: daily, September 1929 to June 1932."
    )

    st.subheader("Growth of an investment")
    monthly = processed().monthly
    levels = pd.DataFrame(
        {
            "total": monthly["tr_index"],
            "real": monthly["real_tr_index"],
            "price": monthly["price"],
        }
    ).dropna(how="all")
    left, middle, right = st.columns([2, 2, 3])
    first = int(levels.index[0].year)
    last = int(levels.index[-1].year) - 1
    start_year = left.slider("Start year", first, last, 1928)
    amount = middle.number_input("Amount ($)", 100, 1_000_000, 10_000, step=1_000)
    chosen = right.multiselect("Series", list(BASES), default=list(BASES), format_func=BASES.get)
    if chosen:
        start = levels.index[levels.index.year >= start_year][0]
        chart(
            interactive.growth_explorer(
                levels[chosen],
                start,
                float(amount),
                f"${amount:,} invested at the end of {start:%b %Y}",
            )
        )
    how_to_read(
        "Log scale: equal vertical distances are equal percentage changes. Monthly data from "
        "1871 (Shiller) are averages of daily closes before 1928 and month-end closes after. "
        "The real line is in the purchasing power of the start month."
    )

    st.subheader("The other seven sections")
    st.markdown(
        """
| Section | Question |
|---|---|
| **Returns and risk** | How much did the market return by decade, year and holding period? |
| **Crashes and recovery** | How often did it fall, how far, and how long until it came back? |
| **Calendar effects** | Do months, weekdays or the election cycle matter after testing honestly? |
| **The economy** | How did stocks behave under inflation, recessions and rate changes? |
| **Forecasts** | Could models using only past information forecast returns, falls or volatility? |
| **Timing strategies** | Did moving-average, momentum or volatility rules beat buy-and-hold? |
| **Lump sum or instalments** | Invest a lump sum at once, in instalments, or after a dip? |
"""
    )

    with st.expander("Data quality report"):
        report = PROJECT_ROOT / "reports" / "data_quality_report.md"
        if report.exists():
            st.markdown(report.read_text())

    footer(
        caveats=[
            "One index in one country over an unusually good century for the US economy. "
            "Other markets did far worse; survivorship matters.",
            "Returns are before taxes, fund fees and trading costs unless a page says otherwise.",
            "Before 1928 monthly values are averages of daily prices, which understates "
            "volatility and drawdowns in that period.",
            "Four daily closes in 1935-1961 are flagged as suspect and kept as published "
            "(see the data quality report).",
        ],
        sources=[SOURCE_YAHOO, SOURCE_SHILLER, SOURCE_FRED, SOURCE_CBOE],
        findings="M2_historical_performance.md",
    )


guarded(body)
