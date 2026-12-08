"""Milestone 6: machine-learning forecasts, scored out of sample against simple baselines.

    uv run python scripts/run_m6_analysis.py

Reads data/processed/ and writes:
    reports/findings/m6_tables.md          every table quoted in the findings report
    reports/figures/m6_*.png               static figures
    reports/figures/interactive/m6_*.html  interactive versions (plotly.js from CDN)
    data/results/m6/                       the same tables, unformatted (Parquet + CSV)

Takes about three minutes: each task refits its models once a year from 1975
and bootstraps every score.
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from marketlens import markdown as md  # noqa: E402
from marketlens.analytics.macro import episodes  # noqa: E402
from marketlens.analytics.macro_effects import recession_table  # noqa: E402
from marketlens.config import Paths  # noqa: E402
from marketlens.data import ProcessedData, load_processed  # noqa: E402
from marketlens.models import experiments as ex  # noqa: E402
from marketlens.models.features import FEATURE_LABELS  # noqa: E402
from marketlens.viz import interactive, static  # noqa: E402

log = logging.getLogger("m6")

TASK_TITLES = {
    "up": "Next month beats the T-bill",
    "drawdown": "A 10% fall within 12 months",
}
# Clusters are numbered by their average inflation. The names describe the
# profiles in m6_tables.md §6 and must be checked if the data change.
CLUSTER_NAMES = {1: "expansion", 2: "slowdown", 3: "inflationary tightening"}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = Paths.default()
    data = load_processed(paths)
    results_dir = paths.root / "data" / "results" / "m6"
    results_dir.mkdir(parents=True, exist_ok=True)

    features, labels = ex.dataset(data)
    classification = {}
    for label in ex.CLASSIFICATION_TASKS:
        log.info("Walk-forward: %s", label)
        classification[label] = ex.classification(features, labels, label)
    log.info("Walk-forward: volatility")
    volatility = ex.volatility(data, features, labels)
    log.info("Clustering")
    regimes = ex.regimes(features, labels)

    tables = collect_tables(features, labels, classification, volatility, regimes)
    for name, frame in tables.items():
        # An unnamed 0..n row number carries no information, so leave it out of the CSV.
        keep_index = frame.index.name is not None or not isinstance(frame.index, pd.RangeIndex)
        frame.to_csv(results_dir / f"{name}.csv", index=keep_index)
        frame.rename(columns=str).to_parquet(results_dir / f"{name}.parquet")

    findings = paths.reports / "findings"
    findings.mkdir(parents=True, exist_ok=True)
    (findings / "m6_tables.md").write_text(
        render_tables(tables, features, data.build["snapshot_id"])
    )
    write_figures(data, tables, classification, volatility, regimes, paths.reports / "figures")
    log.info("Wrote tables, figures and interactive figures")


def collect_tables(
    features: pd.DataFrame,
    labels: pd.DataFrame,
    classification: dict[str, ex.ClassificationResult],
    volatility: ex.VolatilityResult,
    regimes: ex.ClusterResult,
) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {"features": features, "labels": labels}
    for label, result in classification.items():
        predictions = result.predictions
        if label == "drawdown":
            predictions = predictions.join(labels["worst_12m"])
        tables[f"predictions_{label}"] = predictions
        tables[f"scores_{label}"] = result.scores
        tables[f"scores_{label}_by_period"] = ex.classification_by_period(result)
        tables[f"coefficients_{label}"] = result.coefficients
    tables["predictions_volatility"] = volatility.predictions
    tables["scores_volatility"] = volatility.scores
    tables["scores_volatility_by_period"] = ex.volatility_by_period(volatility)
    tables["comparisons"] = ex.comparison_register(
        {
            **{label: r.comparisons for label, r in classification.items()},
            "volatility": volatility.comparisons,
        }
    )
    tables["calibration"] = pd.concat(
        {
            (label, name): frame
            for label, result in classification.items()
            for name, frame in result.calibration.items()
        },
        names=["task", "forecast", "bin"],
    )
    refits = {
        (label, family): frame
        for label, result in [*classification.items(), ("volatility", volatility)]
        for family, frame in result.refits.items()
    }
    tables["refits"] = pd.concat(refits, names=["task", "family", "refit"])
    tables["cluster_labels"] = regimes.labels.to_frame().assign(
        name=regimes.labels.map(CLUSTER_NAMES)
    )
    tables["cluster_silhouettes"] = regimes.silhouettes.to_frame()
    tables["cluster_stability"] = regimes.stability
    tables["cluster_profile"] = regimes.profile.rename(index=CLUSTER_NAMES)
    tables["cluster_outcomes"] = regimes.outcomes.rename(index=CLUSTER_NAMES)
    return tables


def coefficient_summary(coefficients: pd.DataFrame) -> pd.DataFrame:
    """Average standardised coefficient and how often its sign agreed with the average."""
    mean = coefficients.mean()
    same_sign = (coefficients.mul(mean.apply(lambda v: 1 if v >= 0 else -1)) > 0).mean()
    summary = pd.DataFrame(
        {
            "mean": mean,
            "first_refit": coefficients.iloc[0],
            "last_refit": coefficients.iloc[-1],
            "share_same_sign": same_sign,
        }
    )
    ordered = summary.reindex(mean.abs().sort_values(ascending=False).index)
    return ordered.rename(index=FEATURE_LABELS).rename_axis("feature")


def render_tables(tables: dict[str, pd.DataFrame], features: pd.DataFrame, snapshot: str) -> str:
    pct1, sgn1 = md.pct(1), md.pct(1, signed=True)
    p, n3, n2, n0 = md.num(3), md.num(3), md.num(2), md.num(0)
    day = md.date("%Y-%m")
    test = tables["predictions_up"].index

    def scores(name: str) -> str:
        return md.table(
            tables[name],
            {
                "auc": n3,
                "pr_auc": n3,
                "brier": n3,
                "log_loss": n3,
                "brier_skill": sgn1,
                "accuracy": pct1,
                "auc_low": n3,
                "auc_high": n3,
                "share_flagged": pct1,
                "precision": pct1,
                "recall": pct1,
                "rate_when_not_flagged": pct1,
                "brier_skill_low": sgn1,
                "brier_skill_high": sgn1,
            },
        )

    def by_period(name: str) -> str:
        return md.table(
            tables[name],
            {"event_rate": pct1, "auc": n3, "brier_skill": sgn1},
            index=False,
        )

    def chosen(task: str) -> str:
        refits = tables["refits"].xs(task, level="task")
        counts = refits.groupby(level="family")["chosen"].value_counts().rename("refits")
        return md.table(counts.to_frame())

    calibration = tables["calibration"].reset_index()
    stability = tables["cluster_stability"]

    sections = [
        "# Milestone 6 tables",
        "",
        f"Generated by `scripts/run_m6_analysis.py` from processed snapshot `{snapshot}`. "
        "Do not edit by hand.",
        "",
        f"- **Features:** {len(features.columns)} per month, {features.index[0]:%b %Y} to "
        f"{features.index[-1]:%b %Y}, each known at the month-end it is dated "
        "(market closes, as-published economic data, CAPE lagged six months).",
        f"- **Test period:** {test[0]:%b %Y} to {test[-1]:%b %Y}. Models are refitted every "
        "January on all earlier months whose outcome was already known (a purge equal to the "
        "label horizon). Hyperparameters are chosen on the last 60 months of each training "
        "window.",
        "- **Intervals:** 90%, circular block bootstrap (12-month blocks; 24 for the 12-month "
        "drawdown label). **Comparisons:** Diebold-Mariano with Newey-West errors; "
        "`dm_p_adjusted` is Benjamini-Hochberg across every comparison in §5.",
        "- **Brier skill** is 1 - Brier(model) / Brier(base rate); positive means better than "
        "the historical base rate. The base rate's AUC is left blank: a slowly drifting "
        "average has no month-to-month ranking.",
        "- Models are flagged as signalling risk when their forecast is above the training "
        "base rate at their refit (`share_flagged`, `precision`, `recall`).",
        "",
        "## 1. Next month beats the T-bill",
        "",
        scores("scores_up"),
        "",
        by_period("scores_up_by_period"),
        "",
        "## 2. A 10% fall within 12 months",
        "",
        "Outcome measured on daily closes over the next 12 months.",
        "",
        scores("scores_drawdown"),
        "",
        by_period("scores_drawdown_by_period"),
        "",
        "### 2a. Calibration (five equal-sized bins of forecasts)",
        "",
        md.table(
            calibration,
            {"mean_forecast": pct1, "observed_rate": pct1, "months": n0},
            index=False,
        ),
        "",
        "## 3. Next month's realised volatility",
        "",
        "QLIKE is the average loss on variances (lower is better); `rmse_log` and `r2_log` "
        "compare log forecasts with log realised volatility; `mean_ratio` is the average of "
        "forecast / realised.",
        "",
        md.table(
            tables["scores_volatility"],
            {
                "qlike": n3,
                "qlike_low": n3,
                "qlike_high": n3,
                "rmse_log": n3,
                "r2_log": n3,
                "mean_ratio": n2,
            },
        ),
        "",
        "Average QLIKE by half of the test period:",
        "",
        md.table(
            tables["scores_volatility_by_period"],
            {"months": n0}
            | dict.fromkeys(["last_month", "ewma", "garch", "linear", "boosting"], n3),
        ),
        "",
        "## 4. Hyperparameters chosen at each refit",
        "",
        "### 4a. Next month beats the T-bill",
        "",
        chosen("up"),
        "",
        "### 4b. A 10% fall within 12 months",
        "",
        chosen("drawdown"),
        "",
        "### 4c. Volatility",
        "",
        chosen("volatility"),
        "",
        "## 5. Every model against its baselines",
        "",
        "`mean_improvement` is the benchmark's average loss minus the model's (Brier loss for "
        "the probability tasks, QLIKE for volatility); positive means the model did better.",
        "",
        md.table(
            tables["comparisons"],
            {"mean_improvement": md.num(4), "dm_statistic": n2, "dm_p": p, "dm_p_adjusted": p},
            index=False,
        ),
        "",
        "## 6. Logistic coefficients across refits",
        "",
        "Coefficients on standardised features (one standard deviation). `share_same_sign` "
        "is the share of the yearly refits whose coefficient had the sign of the average.",
        "",
        "### 6a. Next month beats the T-bill",
        "",
        md.table(
            coefficient_summary(tables["coefficients_up"]),
            {"mean": n2, "first_refit": n2, "last_refit": n2, "share_same_sign": pct1},
        ),
        "",
        "### 6b. A 10% fall within 12 months",
        "",
        md.table(
            coefficient_summary(tables["coefficients_drawdown"]),
            {"mean": n2, "first_refit": n2, "last_refit": n2, "share_same_sign": pct1},
        ),
        "",
        "## 7. K-Means regimes",
        "",
        "Features standardised over the whole sample (hindsight; descriptive only). Clusters "
        "are numbered by average inflation and named from their profile.",
        "",
        "### 7a. Silhouette by number of clusters",
        "",
        md.table(tables["cluster_silhouettes"], {"silhouette": n3}),
        "",
        "### 7b. Stability (adjusted Rand index; 1 = identical, 0 = chance)",
        "",
        "`seeds_min`: lowest agreement of ten other random starts with the first. "
        "`to_YYYY`: clusters fitted only on data to the end of that year, compared with the "
        "full-sample clusters on the same months.",
        "",
        md.table(stability, dict.fromkeys(stability.columns, n2)),
        "",
        "### 7c. Profile (averages of the clustering features)",
        "",
        md.table(
            tables["cluster_profile"],
            {"months": n0, "share_of_time": pct1, "spells": n0}
            | dict.fromkeys(
                [
                    "inflation",
                    "ip_growth",
                    "unemployment_change",
                    "term_spread",
                    "tbill_change",
                    "volatility_3m",
                    "return_12m",
                ],
                n2,
            ),
        ),
        "",
        "`volatility_3m` is the log of annualised volatility; `return_12m` is a log return.",
        "",
        "### 7d. What followed each regime",
        "",
        "Next month's excess return over the T-bill, annualised (12 x monthly mean); "
        "difference versus all other months by HAC dummy regression (12 lags), BH-adjusted "
        "across the three clusters.",
        "",
        md.table(
            tables["cluster_outcomes"],
            {
                "share_of_time": pct1,
                "annual_mean": sgn1,
                "annual_mean_se": pct1,
                "annual_volatility": pct1,
                "hit_rate": pct1,
                "difference_vs_rest": sgn1,
                "difference_p": p,
                "difference_p_adjusted": p,
                "mean_volatility_next": pct1,
                "share_drawdown_12m": pct1,
            },
        ),
        "",
        "### 7e. Regime spells since 2000",
        "",
        md.table(
            regime_spells(tables["cluster_labels"]["name"]).loc["2000":].reset_index(drop=True),
            {"start": day, "end": day, "months": n0},
            index=False,
        ),
        "",
    ]
    return "\n".join(sections)


def regime_spells(names: pd.Series) -> pd.DataFrame:
    """Consecutive runs of the same regime, indexed by their start."""
    run = (names != names.shift()).cumsum()
    grouped = names.groupby(run)
    spells = pd.DataFrame(
        {
            "regime": grouped.first(),
            "start": grouped.apply(lambda g: g.index[0]),
            "end": grouped.apply(lambda g: g.index[-1]),
            "months": grouped.size(),
        }
    )
    return spells.set_index(spells["start"].rename("first_month"), drop=False)


def write_figures(
    data: ProcessedData,
    tables: dict[str, pd.DataFrame],
    classification: dict[str, ex.ClassificationResult],
    volatility: ex.VolatilityResult,
    regimes: ex.ClusterResult,
    directory: Path,
) -> None:
    interactive_dir = directory / "interactive"
    skill_rows = []
    for label, result in classification.items():
        for model in result.refits:
            row = result.scores.loc[model]
            skill_rows.append(
                {
                    "label": f"{TASK_TITLES[label]}: {model}",
                    "estimate": row["brier_skill"],
                    "low": row["brier_skill_low"],
                    "high": row["brier_skill_high"],
                    "family": model,
                }
            )
    static.save(
        static.skill_intervals(
            pd.DataFrame(skill_rows),
            "No model beat the historical base rate",
            "Brier skill against the base rate, 90% interval (right of zero: better)",
            "Out-of-sample forecasts, January 1975 onward, refitted yearly. Intervals: block "
            "bootstrap (12-month blocks, 24 for the 12-month label).",
        ),
        directory / "m6_forecast_skill.png",
    )
    static.save(
        static.calibration_panels(
            {TASK_TITLES[label]: result.calibration for label, result in classification.items()},
            "Forecast probabilities against what happened",
            "Each point is a fifth of the test months, grouped by forecast. On the grey diagonal, "
            "a forecast of 30% came true 30% of the time.",
        ),
        directory / "m6_calibration.png",
    )
    drawdown = tables["predictions_drawdown"]
    static.save(
        static.probability_timeline(
            drawdown,
            ["logistic"],
            "Probability of a 10% fall within 12 months",
            "Grey: months that were followed by a fall of 10% or more within a year (daily "
            "closes). Logistic model refitted each January; base rate uses only outcomes known "
            "at the time.",
        ),
        directory / "m6_drawdown_probability.png",
    )
    static.save(
        static.volatility_forecasts(
            volatility.predictions.dropna(subset=["realized"]),
            ["garch", "linear"],
            "Next month's volatility: forecasts and outcome",
            "Thin dark line: realised volatility of daily returns in the following month. "
            "GARCH(1,1) and the linear model on log volatility, both refitted each January.",
        ),
        directory / "m6_volatility_forecasts.png",
    )
    static.save(
        static.coefficient_heatmap(
            tables["coefficients_drawdown"],
            "Logistic coefficients for a 10% fall, by refit year",
            "Standardised features: the change in log-odds for a one standard deviation rise. "
            "Red lowers the forecast probability; blue raises it. Colours are capped at +/-1; "
            "the 1979-80 refits, tuned to weak regularisation, reach about 2.",
            limit=1.0,
        ),
        directory / "m6_coefficients_drawdown.png",
    )
    names = tables["cluster_labels"]["name"]
    spells = {name: episodes((names == name).astype(int)) for name in CLUSTER_NAMES.values()}
    levels = data.monthly.loc[names.index[0] : names.index[-1], "real_tr_index"]
    recessions = recession_table(data)
    recessions = recessions[recessions["end"] >= levels.index[0]]
    static.save(
        static.regime_timeline(
            levels,
            spells,
            recessions,
            "K-Means regimes, 1953 to today",
            "Three clusters of seven economic and market features, fitted with hindsight. "
            "Top: real total-return index with NBER recessions shaded.",
        ),
        directory / "m6_regimes.png",
    )

    interactive.save_html(
        interactive.probability_explorer(
            drawdown,
            ["logistic", "boosting"],
            "worst_12m",
            "Probability of a 10% fall within 12 months",
        ),
        interactive_dir / "m6_drawdown_probability.html",
    )
    interactive.save_html(
        interactive.volatility_explorer(
            volatility.predictions,
            ["garch", "linear", "boosting"],
            "Next month's volatility: forecasts and outcome",
        ),
        interactive_dir / "m6_volatility.html",
    )
    interactive.save_html(
        interactive.regime_explorer(
            levels, names, recessions, "K-Means regimes (hover for the regime)"
        ),
        interactive_dir / "m6_regimes.html",
    )


if __name__ == "__main__":
    main()
