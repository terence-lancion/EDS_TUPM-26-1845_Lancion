"""
Stage 5: the statistical analysis.

Conventions, stated once and applied everywhere
-----------------------------------------------
Sample or population
    Every variance and standard deviation here describes a SAMPLE: the
    discharge phases observed in the filtered subset are treated as a sample
    of the plant's operation, not as its complete population.  NumPy's
    ddof=1 is therefore used throughout.  With fewer than two observations a
    sample variance is undefined and is reported as None rather than 0.

Skewness
    Computed from NumPy as the adjusted Fisher-Pearson standardised third
    moment (the "g1" definition, the same one scipy.stats.skew returns with
    its default bias=True):

        g1 = m3 / m2**1.5,  where mk = (1/n) * sum((x - xbar)**k)

    A positive g1 means a longer right tail.  It needs at least three
    observations and a non-zero spread.

Interquartile range
    numpy.percentile with the default linear interpolation, Q1 = 25th and
    Q3 = 75th percentile, IQR = Q3 - Q1.

Outliers
    Tukey's rule: an observation outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR] is
    flagged.  Flagged observations are COUNTED AND KEPT.  Nothing is deleted
    on the strength of this rule, because an unusual cooling rate at a
    wastewater plant may be a genuine operating event just as easily as a
    measurement problem.

Correlation
    Both Pearson and Spearman are computed, and the module states which one
    should be read as primary for the variable pair in question.  Pearson
    measures a linear association and is sensitive to the heavy tails this
    dataset has; Spearman measures a monotonic association through ranks and
    is the appropriate primary choice when the distribution is strongly
    non-normal.  A coefficient is not computed for a constant variable, since
    its denominator is zero and the result would be meaningless.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from analysis.errors import InsufficientDataError

DDOF = 1  # sample statistics throughout
OUTLIER_MULTIPLIER = 1.5
SKEWNESS_DEFINITION = (
    "adjusted Fisher-Pearson standardised third moment g1 = m3 / m2**1.5, "
    "computed from NumPy moments (equivalent to scipy.stats.skew with "
    "bias=True); positive means a longer right tail"
)
VARIANCE_DEFINITION = (
    "sample variance with NumPy ddof=1; units are the squared units of the "
    "variable, while the standard deviation carries the variable's own units"
)


def _clean_array(values: Any) -> np.ndarray:
    """Finite float values only, as a 1-D NumPy array."""
    array = np.asarray(pd.to_numeric(pd.Series(values), errors="coerce"), dtype="float64")
    return array[np.isfinite(array)]


def skewness(values: Any) -> float | None:
    """Adjusted Fisher-Pearson standardised third moment, from NumPy."""
    array = _clean_array(values)
    n = array.size
    if n < 3:
        return None
    deviations = array - array.mean()
    m2 = float(np.mean(deviations**2))
    m3 = float(np.mean(deviations**3))
    if m2 <= 0:
        return None  # constant variable: skewness is undefined
    return m3 / (m2**1.5)


def calculate_descriptive_statistics(
    values: Any, *, name: str, unit: str
) -> dict[str, Any]:
    """Count, mean, median, min, max, range, sd, variance, skewness, IQR.

    Returns None for any statistic that the available number of observations
    cannot support, instead of substituting a zero.
    """
    array = _clean_array(values)
    n = int(array.size)

    result: dict[str, Any] = {
        "variable": name,
        "unit": unit,
        "count": n,
        "missing_or_nonfinite": int(np.size(np.asarray(pd.Series(values))) - n),
        "mean": None,
        "median": None,
        "minimum": None,
        "maximum": None,
        "range": None,
        "standard_deviation": None,
        "variance": None,
        "skewness": None,
        "q1": None,
        "q3": None,
        "iqr": None,
        "ddof": DDOF,
        "statistic_basis": "sample",
    }
    if n == 0:
        result["note"] = "No valid observations for this variable."
        return result

    result["mean"] = float(np.mean(array))
    result["median"] = float(np.median(array))
    result["minimum"] = float(np.min(array))
    result["maximum"] = float(np.max(array))
    result["range"] = float(np.max(array) - np.min(array))

    q1, q3 = (float(v) for v in np.percentile(array, [25, 75]))
    result["q1"] = q1
    result["q3"] = q3
    result["iqr"] = q3 - q1

    if n >= 2:
        result["standard_deviation"] = float(np.std(array, ddof=DDOF))
        result["variance"] = float(np.var(array, ddof=DDOF))
    else:
        result["note"] = (
            "A sample standard deviation and variance need at least two "
            "observations; only one is available."
        )
    result["skewness"] = skewness(array)
    return result


def detect_outliers(values: Any, *, name: str, unit: str) -> dict[str, Any]:
    """Tukey IQR rule.  Flags and counts; never deletes."""
    array = _clean_array(values)
    n = int(array.size)
    if n < 4:
        raise InsufficientDataError(f"an IQR outlier assessment of {name}", n, 4)

    q1, q3 = (float(v) for v in np.percentile(array, [25, 75]))
    iqr = q3 - q1
    lower = q1 - OUTLIER_MULTIPLIER * iqr
    upper = q3 + OUTLIER_MULTIPLIER * iqr
    below = array < lower
    above = array > upper
    flagged = below | above

    return {
        "variable": name,
        "unit": unit,
        "count": n,
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "multiplier": OUTLIER_MULTIPLIER,
        "lower_bound": lower,
        "upper_bound": upper,
        "flagged_total": int(flagged.sum()),
        "flagged_below": int(below.sum()),
        "flagged_above": int(above.sum()),
        "flagged_percent": float(100.0 * flagged.mean()) if n else 0.0,
        "action_taken": (
            "Flagged observations are retained in the analysed dataset. The "
            "rule identifies statistically unusual values; it does not "
            "establish a fault, a sensor failure, or an invalid measurement."
        ),
    }


def _pearson(x: np.ndarray, y: np.ndarray) -> float | None:
    if x.size < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def _spearman(x: np.ndarray, y: np.ndarray) -> float | None:
    """Pearson correlation of the ranks, with ties averaged."""
    if x.size < 3:
        return None
    rx = pd.Series(x).rank(method="average").to_numpy()
    ry = pd.Series(y).rank(method="average").to_numpy()
    if np.std(rx) == 0 or np.std(ry) == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def calculate_correlations(
    frame: pd.DataFrame, pairs: list[tuple[str, str]], *, units: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """Pearson and Spearman for each requested variable pair.

    Pairs with a constant variable return None for the coefficient together
    with the reason, rather than a meaningless number.  The 'primary'
    field names which coefficient should be read for that pair and why.
    """
    units = units or {}
    results: list[dict[str, Any]] = []

    for left, right in pairs:
        entry: dict[str, Any] = {
            "x": left,
            "y": right,
            "x_unit": units.get(left, "unitless"),
            "y_unit": units.get(right, "unitless"),
            "n": 0,
            "pearson_r": None,
            "spearman_rho": None,
            "primary": None,
            "note": None,
        }
        if left not in frame.columns or right not in frame.columns:
            entry["note"] = "One or both variables are not present in the analysed data."
            results.append(entry)
            continue

        pair = frame[[left, right]].apply(pd.to_numeric, errors="coerce").dropna()
        x = pair[left].to_numpy(dtype="float64")
        y = pair[right].to_numpy(dtype="float64")
        entry["n"] = int(x.size)

        if x.size < 3:
            entry["note"] = (
                f"Only {x.size} paired observation(s); a correlation needs at least 3."
            )
            results.append(entry)
            continue
        if np.std(x) == 0 or np.std(y) == 0:
            entry["note"] = (
                "One variable is constant over these observations, so a "
                "correlation coefficient is undefined and is not reported."
            )
            results.append(entry)
            continue

        entry["pearson_r"] = _pearson(x, y)
        entry["spearman_rho"] = _spearman(x, y)

        g1 = skewness(x)
        heavy_tailed = g1 is not None and abs(g1) > 1.0
        entry["primary"] = "spearman" if heavy_tailed else "pearson"
        entry["note"] = (
            "Spearman is read as primary: the cooling-rate distribution is "
            "strongly non-normal, so a rank-based coefficient describes the "
            "association more honestly than Pearson, which the heavy tails "
            "distort."
            if heavy_tailed
            else "Pearson is read as primary: the distribution is close enough "
            "to symmetric for a linear coefficient to be meaningful."
        )
        entry["caution"] = (
            "A correlation describes association only. It does not establish "
            "that one variable causes the other."
        )
        results.append(entry)

    return results


def compare_groups(
    frame: pd.DataFrame,
    *,
    value_column: str,
    group_column: str,
    unit: str,
) -> dict[str, Any]:
    """Descriptive statistics for every group, plus the observed difference.

    No significance test is claimed here; the comparison is descriptive, which
    is what the available evidence supports.  Group sizes are always reported
    so the reader can see the denominators.
    """
    if value_column not in frame.columns or group_column not in frame.columns:
        return {
            "value_column": value_column,
            "group_column": group_column,
            "groups": [],
            "note": "The requested value or grouping column is not present.",
        }

    groups: list[dict[str, Any]] = []
    for label, chunk in frame.groupby(group_column, dropna=True, observed=True):
        stats = calculate_descriptive_statistics(
            chunk[value_column], name=value_column, unit=unit
        )
        stats["group"] = str(label)
        groups.append(stats)

    groups.sort(key=lambda item: item["group"])

    result: dict[str, Any] = {
        "value_column": value_column,
        "group_column": group_column,
        "unit": unit,
        "group_count": len(groups),
        "groups": groups,
    }

    usable = [g for g in groups if g["mean"] is not None]
    if len(usable) == 2:
        first, second = usable
        result["mean_difference"] = first["mean"] - second["mean"]
        result["median_difference"] = first["median"] - second["median"]
        result["difference_described_as"] = f"{first['group']} minus {second['group']}"
    elif len(usable) < 2:
        result["note"] = (
            "Fewer than two groups have usable observations, so no comparison "
            "is reported."
        )
    return result
