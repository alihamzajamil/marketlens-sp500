"""The MarketLens-specific validation suite, built from the generic checks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketlens.config import Settings
from marketlens.processing.construct import (
    BASIS_CLOSE,
    BASIS_MIXED,
    CPI_SHILLER,
    PRICE_SHILLER_AVERAGE,
    TR_CONSTRUCTED,
    construct_daily_total_return,
)
from marketlens.processing.sources import ParsedSources
from marketlens.quality.checks import (
    CheckResult,
    TrackingStats,
    check_agreement,
    check_index,
    check_isolated_reversals,
    check_large_moves,
    check_missing_periods,
    check_range,
    check_same_calendar,
    check_staleness,
    tracking_stats,
)

SHUTDOWN_2025 = {pd.Timestamp("2025-10-31"): "not published by BLS (federal government shutdown)"}
KNOWN_GAPS = {"cpi_nsa": SHUTDOWN_2025, "cpi_sa": SHUTDOWN_2025, "unemployment_rate": SHUTDOWN_2025}

# Plausibility bounds. These catch unit or parsing errors (a rate in basis
# points, a misaligned column), not unusual-but-real values.
FRED_RANGES: dict[str, tuple[float, float]] = {
    "cpi_nsa": (1, 1_000),
    "cpi_sa": (1, 1_000),
    "unemployment_rate": (0, 30),
    "fed_funds_rate": (0, 25),
    "tbill_3m": (-1, 20),
    "treasury_10y": (0, 20),
    "industrial_production": (0, 500),
    "nber_recession": (0, 1),
    "real_gdp": (100, 1_000_000),
    "tbill_3m_daily": (-1, 20),
    "treasury_10y_daily": (0, 20),
    "term_spread_10y2y_daily": (-5, 5),
    "vix_fred": (5, 100),
}

# How old the last observation may be at snapshot time before we warn.
# Monthly macro data arrives ~2-6 weeks after month end; GDP ~1 month after
# quarter end; Shiller dividends lag by about a quarter.
MAX_AGE_DAYS = {"D": 10, "M": 75, "Q": 200}
MAX_AGE_SHILLER_DIVIDENDS = 150

# Constructed vs official total return (decision D6). The thresholds are set
# at what would matter to an investor: 0.15 pp a year is a few percent of the
# average dividend yield, and 1 pp is well inside a typical year's noise.
TR_MAX_CAGR_DIFFERENCE = 0.0015
TR_MAX_ANNUAL_DIFFERENCE = 0.01

LARGE_DAILY_MOVE = 0.10


@dataclass(frozen=True)
class ValidationResult:
    checks: list[CheckResult]
    tracking: TrackingStats
    splice_notes: list[str]

    @property
    def failed(self) -> list[CheckResult]:
        return [c for c in self.checks if c.status == "fail"]


def validate(
    parsed: ParsedSources,
    settings: Settings,
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    as_of: pd.Timestamp,
) -> ValidationResult:
    checks: list[CheckResult] = []
    checks += _market_source_checks(parsed, as_of)
    checks += _fred_checks(parsed, settings, as_of)

    tracking = _total_return_tracking(parsed)
    checks.append(_tracking_check(tracking))
    checks += _processed_checks(daily, monthly)

    return ValidationResult(
        checks=checks, tracking=tracking, splice_notes=_splice_notes(parsed, daily, monthly)
    )


def _market_source_checks(parsed: ParsedSources, as_of: pd.Timestamp) -> list[CheckResult]:
    price, official, vix, shiller = (
        parsed.sp500_price,
        parsed.sp500_tr,
        parsed.vix,
        parsed.shiller.data,
    )
    results = [
        check_index("^GSPC", price.index),
        check_range("^GSPC", price["close"], 1, 100_000),
        check_large_moves("^GSPC", price["close"], LARGE_DAILY_MOVE),
        check_isolated_reversals("^GSPC", price["close"]),
        check_staleness("^GSPC", price.index[-1], as_of, MAX_AGE_DAYS["D"]),
        check_index("^SP500TR", official.index),
        check_range("^SP500TR", official["close"], 1, 1_000_000),
        check_staleness("^SP500TR", official.index[-1], as_of, MAX_AGE_DAYS["D"]),
        check_same_calendar(
            "^GSPC vs ^SP500TR", price.loc[official.index[0] :].index, official.index
        ),
        check_index("VIX (CBOE)", vix.index),
        check_range("VIX (CBOE)", vix["close"], 5, 100),
        check_staleness("VIX (CBOE)", vix.index[-1], as_of, MAX_AGE_DAYS["D"]),
        check_agreement(
            "VIX: CBOE vs FRED VIXCLS", vix["close"], parsed.fred["vix_fred"], tolerance=0.005
        ),
        check_range("Shiller price", shiller["price"], 1, 100_000),
        check_range("Shiller CPI", shiller["cpi"], 1, 1_000),
        check_staleness(
            "Shiller dividends",
            _last_observed(shiller["dividend"]),
            as_of,
            MAX_AGE_SHILLER_DIVIDENDS,
        ),
        # Shiller takes CPI-U from BLS, so overlapping months should match exactly.
        # His last few months are estimates, but those have no BLS value to compare.
        check_agreement(
            "CPI: Shiller vs BLS (FRED)",
            shiller["cpi"],
            parsed.fred["cpi_nsa"],
            tolerance=1e-6,
            relative=True,
        ),
    ]

    off_calendar = pd.DatetimeIndex(vix.index.difference(price.index))
    results.append(
        CheckResult(
            "VIX (CBOE)",
            "alignment to equity calendar",
            "info",
            f"{len(off_calendar)} VIX dates with no S&P 500 close are dropped when aligned"
            + (
                f": {', '.join(off_calendar.strftime('%Y-%m-%d')[:5])}" if len(off_calendar) else ""
            ),
        )
    )
    return results


def _fred_checks(
    parsed: ParsedSources, settings: Settings, as_of: pd.Timestamp
) -> list[CheckResult]:
    results = []
    for spec in settings.fred_series:
        values = parsed.fred[spec.column]
        name = f"FRED {spec.series_id}"
        results.append(check_index(name, values.index))
        low, high = FRED_RANGES[spec.column]
        results.append(check_range(name, values, low, high))
        results.append(
            check_staleness(name, _last_observed(values), as_of, MAX_AGE_DAYS[spec.frequency])
        )
        if spec.frequency in ("M", "Q"):
            results.append(
                check_missing_periods(name, values, spec.frequency, KNOWN_GAPS.get(spec.column))
            )
        else:
            blanks = int(values.isna().sum())
            results.append(
                CheckResult(
                    name,
                    "blank rows",
                    "info",
                    f"{blanks} blank rows (market holidays); left as NaN in interim, never filled",
                )
            )
    return results


def _total_return_tracking(parsed: ParsedSources) -> TrackingStats:
    constructed = construct_daily_total_return(
        parsed.sp500_price["close"], parsed.shiller.data["dividend"]
    )
    official = parsed.sp500_tr["close"].pct_change()
    return tracking_stats(constructed, official)


def _tracking_check(stats: TrackingStats) -> CheckResult:
    ok = (
        abs(stats.cagr_difference) <= TR_MAX_CAGR_DIFFERENCE
        and stats.max_abs_annual_difference <= TR_MAX_ANNUAL_DIFFERENCE
    )
    detail = (
        f"{stats.start:%Y-%m-%d} to {stats.end:%Y-%m-%d}: CAGR {stats.cagr_candidate:.3%} vs "
        f"{stats.cagr_reference:.3%} ({stats.cagr_difference * 100:+.3f} pp/yr); "
        f"worst calendar year {stats.worst_year} off by "
        f"{stats.max_abs_annual_difference * 100:.2f} pp"
    )
    return CheckResult(
        "Constructed vs official total return", "tracking", "pass" if ok else "fail", detail
    )


def _processed_checks(daily: pd.DataFrame, monthly: pd.DataFrame) -> list[CheckResult]:
    results = [
        check_index("market_daily", daily.index),
        check_index("market_monthly", monthly.index),
    ]

    contiguous = monthly.index.equals(pd.date_range(monthly.index[0], monthly.index[-1], freq="ME"))
    results.append(
        CheckResult(
            "market_monthly",
            "contiguous months",
            "pass" if contiguous else "fail",
            f"{monthly.index[0]:%Y-%m} to {monthly.index[-1]:%Y-%m}",
        )
    )

    # Monthly total returns from 1928 are meant to be exactly the compounded
    # daily returns. If they ever drift apart, the two frequencies would tell
    # different stories, so this is a hard failure.
    from_daily = (1.0 + daily["tr_return"]).resample("ME").prod() - 1.0
    close_months = monthly.index[monthly["return_basis"] == BASIS_CLOSE]
    gap = (monthly.loc[close_months, "total_return"] - from_daily.reindex(close_months)).abs().max()
    results.append(
        CheckResult(
            "market_monthly",
            "matches compounded daily returns",
            "pass" if gap < 1e-9 else "fail",
            f"max difference {gap:.2e} over {len(close_months)} months",
        )
    )

    for name, frame, column in [
        ("market_daily", daily, "tr_index"),
        ("market_monthly", monthly, "real_tr_index"),
    ]:
        values = frame[column].dropna()
        results.append(
            CheckResult(
                name,
                f"{column} positive and finite",
                "pass" if bool(np.isfinite(values).all() and (values > 0).all()) else "fail",
                f"{len(values)} values",
            )
        )
    return results


def _splice_notes(parsed: ParsedSources, daily: pd.DataFrame, monthly: pd.DataFrame) -> list[str]:
    notes = []

    constructed = daily.index[daily["tr_source"] == TR_CONSTRUCTED]
    notes.append(
        f"Daily total return is constructed from Shiller dividends for {len(constructed):,} days "
        f"({constructed[0]:%Y-%m-%d} to {constructed[-1]:%Y-%m-%d}); official ^SP500TR thereafter."
    )

    averaged = monthly.index[monthly["price_source"] == PRICE_SHILLER_AVERAGE]
    notes.append(
        f"Monthly prices are Shiller monthly averages for {len(averaged):,} months "
        f"({averaged[0]:%Y-%m} to {averaged[-1]:%Y-%m}); month-end closes thereafter."
    )

    mixed = pd.DatetimeIndex(monthly.index[monthly["return_basis"] == BASIS_MIXED])
    notes.append(
        "Splice month with a mixed return basis (average to close): "
        + ", ".join(mixed.strftime("%Y-%m"))
        + ". Its monthly return is not comparable with its neighbours."
    )

    shiller_cpi = monthly.index[monthly["cpi_source"] == CPI_SHILLER]
    notes.append(
        f"CPI comes from Shiller for {len(shiller_cpi):,} months "
        f"({shiller_cpi[0]:%Y-%m} to {shiller_cpi[-1]:%Y-%m})."
    )

    interpolated = pd.DatetimeIndex(monthly.index[monthly["cpi_interpolated"]])
    if len(interpolated):
        notes.append(
            "CPI geometrically interpolated (single missing month, flagged in `cpi_interpolated`): "
            + ", ".join(interpolated.strftime("%Y-%m"))
            + ". Cumulative real returns across the gap are exact; "
            "the split between the two months is estimated."
        )

    last_daily = daily.index[-1]
    if last_daily > monthly.index[-1]:
        notes.append(
            f"{last_daily:%B %Y} is excluded from monthly data because it is incomplete "
            f"(daily data ends {last_daily:%Y-%m-%d})."
        )

    notes.append(
        "Quarterly GDP is carried forward for the two months between releases in "
        "`macro_monthly_available` only. The reference-period panel is never filled."
    )
    return notes


def _last_observed(values: pd.Series) -> pd.Timestamp:
    return pd.DatetimeIndex(values.dropna().index)[-1]
