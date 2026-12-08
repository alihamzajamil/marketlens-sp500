"""Crashes and recovery (M3): every decline, how long recovery took, what came after."""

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
    processed,
    result,
    table,
)

from marketlens.viz import interactive

CLASSES = ["pullback", "correction", "bear market", "severe bear market"]
BASES = {"total": "Total return", "real": "Real total return"}
DEFINITIONS = {
    "new_high": "From an all-time high (primary)",
    "swing": "From any local peak (swing)",
}


def body() -> None:
    header(
        "Crashes and recovery",
        "How often did the index fall, how far, how long until it came back, and was buying "
        "after a fall rewarded?",
        "An episode runs from an all-time high to the next return to that high. Pullbacks "
        "are 5-10% declines, corrections 10-20%, bear markets 20-30% and severe bear markets "
        "30% or more. Recovery time depends on whether you count dividends and inflation.",
    )

    database = result("m3", "crash_database")
    close = processed().daily["close"].dropna()
    chart(
        interactive.drawdown_explorer(
            close, database, "Price index below its previous all-time high, 1928 onward"
        )
    )
    how_to_read(
        "Shaded bands mark corrections and bear markets from peak to recovery; hover a "
        "triangle for an episode's dates, depth and recovery time. Drag the slider under the "
        "chart to zoom."
    )

    st.subheader("Crash database")
    classes = st.multiselect("Depth class", CLASSES, default=CLASSES[1:])
    depth = st.slider("Minimum depth", 0.05, 0.85, 0.05, 0.05, format="%.2f")
    shown = database[database["depth_class"].isin(classes) & (database["depth"] <= -depth)]
    st.caption(f"{len(shown)} of {len(database)} episodes since 1928.")
    table(
        shown[
            [
                "peak",
                "trough",
                "recovery",
                "depth",
                "depth_class",
                "days_peak_to_trough",
                "days_trough_to_recovery",
                "years_to_even_price",
                "years_to_even_total",
                "years_to_even_real",
                "recovered",
            ]
        ],
        percent=["depth"],
        decimals={"years_to_even_price": 1, "years_to_even_total": 1, "years_to_even_real": 1},
    )
    table(
        result("m3", "recovery_by_class"),
        percent=["median_depth"],
        decimals={
            c: 1
            for c in [
                "median_months_to_trough",
                "median_years_to_even_price",
                "median_years_to_even_total",
                "median_years_to_even_real",
                "longest_years_price",
            ]
        },
    )

    deep = database[database["depth"] <= -0.20]
    chart(interactive.break_even_explorer(deep, "Years until back to even after a 20%+ decline"))
    how_to_read(
        "Hollow markers have not recovered yet. Price-only recoveries ignore dividends; real "
        "recoveries also account for inflation, so they can take much longer (1973, 2000)."
    )

    st.subheader("Did declines keep going?")
    table(
        result("m3", "further_decline"),
        percent=["reached 10%", "reached 20%", "reached 30%"],
        decimals={"episodes": 0},
    )
    how_to_read("Share of episodes that reached one depth and went on to a deeper one.")

    st.subheader("Returns after buying into a decline")
    left, right = st.columns(2)
    definition = left.radio("Decline measured", list(DEFINITIONS), format_func=DEFINITIONS.get)
    basis = right.radio("Return", list(BASES), format_func=BASES.get)
    events = result("m3", f"events_{definition}")
    after = result("m3", f"after_{definition}_{basis}")
    everyday = after.xs("every day", level="after")
    chart(
        interactive.returns_after_declines_explorer(
            {
                DEFINITIONS[definition]: events.rename(
                    columns={f"{basis}_{h}y": f"total_{h}y" for h in (1, 3, 5)}
                )
            },
            everyday,
            f"{BASES[basis]} after a decline, by threshold and horizon",
        )
    )
    how_to_read(
        "Each dot is one occasion the decline reached the threshold. The grey band is the "
        "10th-90th percentile of returns from every trading day, and the grey line its median."
    )
    table(
        after.reset_index(),
        percent=[
            "mean",
            "median",
            "p10",
            "p90",
            "worst",
            "share_positive",
            "difference_vs_every_day",
        ],
        decimals={"p_value": 2},
        index=False,
    )
    how_to_read(
        "p-values come from shifting the whole set of event dates by a random offset, which "
        "keeps how events cluster in time. A naive test would overstate significance."
    )

    footer(
        caveats=[
            "A correction is in progress at the end of the data; it is counted as an "
            "unrecovered episode and nothing here predicts how it ends.",
            "Episodes use the price index; total and real recovery dates add dividends and CPI.",
            "Forward returns after declines overlap heavily, especially after small declines.",
            "None of the 48 decline-vs-every-day comparisons is significant at 10%.",
        ],
        sources=[SOURCE_YAHOO, SOURCE_SHILLER, "Tables: `data/results/m3/`"],
        findings="M3_crashes_and_recovery.md",
    )


guarded(body)
