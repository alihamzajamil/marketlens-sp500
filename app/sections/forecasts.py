"""Forecasts (M6): walk-forward models for direction, 10% falls and volatility; regimes."""

from __future__ import annotations

import streamlit as st
from common import (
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
    table,
)

from marketlens.viz import interactive

TASKS = {
    "up": ("Next month beats the T-bill", None),
    "drawdown": ("A 10% fall within 12 months", "worst_12m"),
}
SCORE_PERCENT = [
    "brier_skill",
    "accuracy",
    "share_flagged",
    "precision",
    "recall",
    "rate_when_not_flagged",
    "brier_skill_low",
    "brier_skill_high",
]


def body() -> None:
    header(
        "Forecasts",
        "Could models using only information available at the time have forecast next "
        "month's direction, a coming 10% fall, or next month's volatility better than "
        "simple baselines?",
        "Each model is refitted every January on data up to that point and scored on the "
        "following year, from 1975 (walk-forward, with a purge so no training label overlaps "
        "the test period). **These are research results, not trading signals.** The short "
        "answer: direction no, falls barely, volatility yes.",
    )

    st.subheader("Probability forecasts")
    task = st.radio("Target", list(TASKS), format_func=lambda k: TASKS[k][0], horizontal=True)
    title, detail = TASKS[task]
    predictions = result("m6", f"predictions_{task}")
    chart(
        interactive.probability_explorer(
            predictions, ["logistic", "boosting"], detail, f"Forecast probability: {title.lower()}"
        )
    )
    how_to_read(
        "Base rate: the historical share of months the event happened, up to that point. "
        "A model is only useful if it beats that line. Hover for what actually happened."
    )
    scores = result("m6", f"scores_{task}")
    table(
        scores,
        percent=SCORE_PERCENT,
        decimals={c: 3 for c in ["auc", "pr_auc", "brier", "log_loss", "auc_low", "auc_high"]},
    )
    how_to_read(
        "Brier skill below zero means worse than the base rate. AUC 0.5 is no ranking "
        "ability. The _low and _high columns are 90% block-bootstrap intervals."
    )
    calibration = result("m6", "calibration").reset_index()
    left, right = st.columns(2)
    with left:
        chart(
            interactive.calibration_explorer(
                calibration[calibration["task"] == task], "Calibration: forecast against outcome"
            )
        )
    with right:
        st.markdown("**By sub-period**")
        by_period = result("m6", f"scores_{task}_by_period")
        table(by_period, percent=["event_rate", "brier_skill"], decimals={"auc": 3}, index=False)

    st.subheader("Volatility forecasts")
    volatility = result("m6", "predictions_volatility")
    options = [c for c in volatility.columns if c != "realized"]
    chosen = st.multiselect("Forecasts", options, default=["garch", "linear", "boosting"])
    chart(interactive.volatility_explorer(volatility, chosen, "Next month's volatility"))
    table(
        result("m6", "scores_volatility"),
        decimals={
            c: 3 for c in ["qlike", "qlike_low", "qlike_high", "rmse_log", "r2_log", "mean_ratio"]
        },
    )
    how_to_read("QLIKE: lower is better. mean_ratio above 1 means forecasts ran too high.")

    st.subheader("Do the models beat their baselines?")
    table(
        result("m6", "comparisons"),
        decimals={"mean_improvement": 4, "dm_statistic": 2, "dm_p": 3, "dm_p_adjusted": 3},
        index=False,
    )
    how_to_read(
        "Diebold-Mariano tests of each model against its baseline, adjusted across all ten "
        "comparisons. None is significant after adjustment."
    )

    with st.expander("What drove the 10% fall model (standardised coefficients by refit)"):
        st.line_chart(result("m6", "coefficients_drawdown"), height=320)

    st.subheader("Recurring economic regimes (K-Means)")
    names = result("m6", "cluster_labels")["name"]
    levels = processed().monthly["real_tr_index"].loc[names.index[0] : names.index[-1]]
    recessions = result("m5", "recessions")
    recessions = recessions[recessions["end"] >= levels.index[0]]
    chart(
        interactive.regime_explorer(
            levels, names, recessions, "K-Means regimes (hover for the regime)"
        )
    )
    table(
        result("m6", "cluster_profile"),
        percent=["share_of_time", "return_12m"],
        decimals={
            c: 2
            for c in [
                "inflation",
                "ip_growth",
                "unemployment_change",
                "term_spread",
                "tbill_change",
                "volatility_3m",
            ]
        },
    )
    table(
        result("m6", "cluster_outcomes"),
        percent=[
            "share_of_time",
            "annual_mean",
            "annual_mean_se",
            "annual_volatility",
            "hit_rate",
            "difference_vs_rest",
            "mean_volatility_next",
            "share_drawdown_12m",
        ],
        decimals={"difference_p": 3, "difference_p_adjusted": 3},
    )

    footer(
        caveats=[
            "Out-of-sample means 1975 onward with yearly refits. Hyperparameters were chosen "
            "on validation years inside each training window only.",
            "Macro inputs are the latest revised data, shifted by publication lags; first-"
            "release data might score worse.",
            "Leakage tests (perturbing data after a cut-off) are part of the test suite.",
            "See `docs/MODEL_LIMITATIONS.md` for what these models must not be used for.",
        ],
        sources=[SOURCE_YAHOO, SOURCE_SHILLER, SOURCE_FRED, "Tables: `data/results/m6/`"],
        findings="M6_machine_learning.md",
    )


guarded(body)
