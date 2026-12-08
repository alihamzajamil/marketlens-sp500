"""Calendar effects (M4): month, quarter, weekday, turn of month, election cycle."""

from __future__ import annotations

import streamlit as st
from common import SOURCE_YAHOO, chart, footer, guarded, header, how_to_read, result, table

from marketlens.viz import interactive

EFFECTS = {
    "month": ("Month of year", "Monthly total return, 1928 onward", (100, "percentage points")),
    "quarter": ("Quarter", "Quarterly total return, 1928 onward", (100, "percentage points")),
    "weekday": ("Day of week", "Daily price return, 1953 onward", (10_000, "basis points a day")),
    "turn_of_month": (
        "Turn of month",
        "Daily price return, 1953 onward; last trading day and first three of each month",
        (10_000, "basis points a day"),
    ),
    "cycle": (
        "Presidential cycle",
        "Calendar-year total return, 1928 onward",
        (100, "percentage points"),
    ),
}
STAT_COLUMNS = ["mean", "median", "std", "hit_rate", "difference_vs_rest"]


def body() -> None:
    header(
        "Calendar effects",
        "Do returns depend on the month, the weekday, the turn of the month or the "
        "presidential cycle, once you allow for testing many calendar buckets at once?",
        "With twelve months to choose from, one will usually look 'significant' by chance. "
        "Every p-value here is shown raw and adjusted for the number of tests "
        "(Benjamini-Hochberg), and each effect is checked across sub-periods.",
    )

    st.subheader("Every month since 1928")
    grid = result("m4", "year_by_month")
    span = st.slider(
        "Years",
        int(grid.index.min()),
        int(grid.index.max()),
        (int(grid.index.min()), int(grid.index.max())),
    )
    limit = st.select_slider(
        "Colour scale limit",
        [0.05, 0.10, 0.15, 0.20],
        value=0.10,
        format_func=lambda v: f"±{v:.0%}",
    )
    chart(
        interactive.return_heatmap_explorer(
            grid.loc[span[0] : span[1]], limit, "Monthly total return"
        )
    )

    st.subheader("One effect at a time")
    key = st.selectbox("Effect", list(EFFECTS), format_func=lambda k: EFFECTS[k][0])
    name, sample, (scale, unit) = EFFECTS[key]
    effects = result("m4", f"{key}_effects")
    alpha = st.select_slider("Significance level", [0.01, 0.05, 0.10], value=0.05)
    significant = effects["welch_p_adjusted"] < alpha
    chart(
        interactive.bucket_bars(
            effects["difference_vs_rest"] * scale,
            significant,
            f"{name}: average minus the rest ({unit})",
            unit,
            tickformat=".2f",
        )
    )
    how_to_read(
        f"Sample: {sample}. Dark bars differ from the other buckets at the chosen level after "
        "adjustment for multiple tests; grey bars do not."
    )
    table(
        effects,
        percent=["mean", "median", "std", "hit_rate", "difference_vs_rest"],
        decimals={
            c: 3
            for c in ["welch_p", "rank_p", "hit_rate_p", "welch_p_adjusted", "hit_rate_p_adjusted"]
        },
    )

    st.markdown("**Does it hold up in every sub-period?**")
    stability = result("m4", f"{key}_stability")
    table(
        stability.drop(columns=["same_sign"]) * scale,
        decimals={c: 2 for c in stability.columns},
    )
    how_to_read(
        f"Bucket minus the rest, in {unit}, for each sub-period. An effect that changes sign "
        "between periods is unlikely to be something to rely on."
    )
    chart(
        interactive.stability_explorer(
            {EFFECTS[k][0]: result("m4", f"{k}_stability") for k in EFFECTS},
            {
                EFFECTS[k][0]: [
                    c for c in result("m4", f"{k}_stability").columns if c != "same_sign"
                ]
                for k in EFFECTS
            },
            {EFFECTS[k][0]: EFFECTS[k][2] for k in EFFECTS},
            "Every effect across sub-periods",
        )
    )

    st.subheader("Volatility by month")
    table(
        result("m4", "volatility_by_month"),
        percent=["median", "mean", "p90"],
        decimals={"ratio_vs_rest": 2, "welch_p": 3, "welch_p_adjusted": 3},
    )

    st.subheader("Every test run")
    register = result("m4", "register")
    only = st.toggle("Only tests significant after adjusting across all tests", value=False)
    if only:
        register = register[register["p_adjusted_all_tests"] < alpha]
    table(
        register,
        decimals={"p": 4, "p_adjusted_in_family": 4, "p_adjusted_all_tests": 4},
        index=False,
        height=360,
    )
    power = result("m4", "power")
    table(power, decimals={"std": 4, "minimum_detectable_difference": 4, "kruskal_wallis_p": 4})
    how_to_read(
        "Minimum detectable difference: the smallest gap between a bucket and the rest that "
        "the sample could reliably detect. The presidential cycle has too few years to "
        "detect anything but a very large effect."
    )

    footer(
        caveats=[
            "Monthly and yearly effects use total returns; daily effects use price returns from "
            "1953, after Saturday trading ended.",
            "Patterns found after decades of people looking for them tend to shrink once "
            "published (Monday effect, January effect).",
            "Statistical significance is not economic significance: the turn-of-month gap is "
            "a few basis points a day, before trading costs.",
        ],
        sources=[SOURCE_YAHOO, "Tables: `data/results/m4/`"],
        findings="M4_seasonality.md",
    )


guarded(body)
