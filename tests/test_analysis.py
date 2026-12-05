"""Pipeline and statistics tests.

The statistical functions are checked against values computed independently
with NumPy, and the error handling is checked by feeding the pipeline data it
should refuse rather than silently work around.
"""

import numpy as np
import pandas as pd
import pytest

from analysis.cooling_rates import (
    apply_unique_filter,
    calculate_cooling_rates,
    clean_dataset,
    identify_discharge_phases,
)
from analysis.data_loader import REQUIRED_RAW_COLUMNS, load_dataset, standardize_data
from analysis.errors import (
    DatasetFileNotFoundError,
    EmptySubsetError,
    InsufficientDataError,
    MissingColumnError,
)
from analysis.statistics import (
    calculate_correlations,
    calculate_descriptive_statistics,
    compare_groups,
    detect_outliers,
    skewness,
)


# ------------------------------------------------------------ statistics
def test_descriptive_statistics_match_numpy():
    values = np.random.default_rng(7).normal(15, 2, 500)
    stats = calculate_descriptive_statistics(values, name="t", unit="deg C")
    assert stats["count"] == 500
    assert stats["mean"] == pytest.approx(float(np.mean(values)))
    assert stats["median"] == pytest.approx(float(np.median(values)))
    assert stats["standard_deviation"] == pytest.approx(float(np.std(values, ddof=1)))
    assert stats["variance"] == pytest.approx(float(np.var(values, ddof=1)))
    assert stats["range"] == pytest.approx(float(values.max() - values.min()))
    assert stats["ddof"] == 1


def test_skewness_matches_scipy_definition():
    scipy_stats = pytest.importorskip("scipy.stats")
    values = np.random.default_rng(3).gamma(2.0, 1.0, 800)
    assert skewness(values) == pytest.approx(float(scipy_stats.skew(values)))


def test_statistics_do_not_invent_values_for_tiny_samples():
    stats = calculate_descriptive_statistics([21.5], name="t", unit="deg C")
    assert stats["count"] == 1
    assert stats["standard_deviation"] is None  # not zero
    assert stats["variance"] is None
    assert stats["skewness"] is None


def test_outlier_rule_flags_without_deleting():
    values = list(np.zeros(100)) + [50.0, -50.0]
    result = detect_outliers(values, name="r", unit="deg C/min")
    assert result["count"] == 102  # nothing removed
    assert result["flagged_total"] == 2
    assert result["multiplier"] == 1.5


def test_outlier_rule_refuses_a_tiny_sample():
    with pytest.raises(InsufficientDataError):
        detect_outliers([1.0, 2.0], name="r", unit="u")


def test_correlation_is_not_reported_for_a_constant_variable():
    frame = pd.DataFrame({"a": [5.0] * 20, "b": range(20)})
    result = calculate_correlations(frame, [("a", "b")])[0]
    assert result["pearson_r"] is None
    assert "constant" in result["note"]


def test_correlation_matches_numpy():
    rng = np.random.default_rng(11)
    x = rng.normal(size=300)
    frame = pd.DataFrame({"x": x, "y": 2 * x + rng.normal(scale=0.4, size=300)})
    result = calculate_correlations(frame, [("x", "y")])[0]
    assert result["pearson_r"] == pytest.approx(float(np.corrcoef(frame.x, frame.y)[0, 1]))


def test_group_comparison_reports_every_group_size():
    frame = pd.DataFrame(
        {"rate": [1.0, 2.0, 3.0, 10.0, 11.0], "grp": ["a", "a", "a", "b", "b"]}
    )
    result = compare_groups(
        frame, value_column="rate", group_column="grp", unit="deg C/min"
    )
    assert result["group_count"] == 2
    assert [g["count"] for g in result["groups"]] == [3, 2]
    assert result["mean_difference"] == pytest.approx(2.0 - 10.5)


# ------------------------------------------------------------- pipeline
def _synthetic_frame(minutes: int = 120) -> pd.DataFrame:
    """A small, well-formed stand-in with a known cooling trend."""
    times = pd.date_range("2023-01-01", periods=minutes, freq="2min", tz="UTC")
    tank1 = np.linspace(20.0, 19.0, minutes)
    tank2 = tank1 - 0.1
    # Alternate the discharging tank in four blocks, so the frame contains
    # several complete phases rather than one long run.
    block = max(minutes // 4, 1)
    outlet = np.where((np.arange(minutes) // block) % 2 == 0, 1, 2)
    return pd.DataFrame(
        {
            "time": times.astype(str),
            "timestamp_utc": times,
            "timestamp_local": times,
            "temp_tank1_c": tank1,
            "temp_tank2_c": tank2,
            "temp_tank1_quality": 0.0,
            "temp_tank2_quality": 0.0,
            "outlet_tank": pd.array(outlet, dtype="Int64"),
            "inlet_tank": pd.array(np.where(outlet == 1, 2, 1), dtype="Int64"),
            "outlet_tank_quality": 0.0,
            "inlet_flow": np.linspace(1000, 2000, minutes),
            "inlet_flow_quality": 0.0,
        }
    )


def test_pipeline_computes_a_known_cooling_rate():
    frame = _synthetic_frame()
    filtered, summary = apply_unique_filter(frame)
    cleaned, summary = clean_dataset(filtered, summary=summary)
    _, phases, summary = calculate_cooling_rates(cleaned, summary=summary)

    assert summary.phases_analysed >= 2
    # Tank 1 falls 20.0 -> about 19.5 over the first half: a positive rate.
    first = phases.iloc[0]
    expected = (first["initial_temp_c"] - first["final_temp_c"]) / first["duration_min"]
    assert first["cooling_rate_c_per_min"] == pytest.approx(expected)
    assert first["cooling_rate_c_per_min"] > 0  # positive means it cooled


def test_rate_is_not_computed_across_a_gap():
    frame = _synthetic_frame(40)
    # Punch a three-hour hole in the middle of a single-tank run.
    frame.loc[20:, "timestamp_utc"] = frame.loc[20:, "timestamp_utc"] + pd.Timedelta(hours=3)
    frame["outlet_tank"] = pd.array([1] * len(frame), dtype="Int64")
    filtered, summary = apply_unique_filter(frame)
    cleaned, summary = clean_dataset(filtered, summary=summary)
    # identify_discharge_phases is used directly here: the point of the test is
    # the phase boundary, not the minimum-phase-count rule.
    _, summary = identify_discharge_phases(cleaned, summary=summary)
    # The gap must split the run into two phases rather than bridging it.
    assert summary.phases_identified == 2


def test_bad_quality_readings_are_removed():
    frame = _synthetic_frame()
    frame.loc[:19, "temp_tank1_quality"] = 1.0
    filtered, summary = apply_unique_filter(frame)
    _, summary = clean_dataset(filtered, summary=summary)
    assert summary.rows_removed_bad_quality == 20


def test_negative_inflow_is_blanked_but_the_row_is_kept():
    frame = _synthetic_frame()
    frame.loc[:9, "inlet_flow"] = -500.0
    filtered, summary = apply_unique_filter(frame)
    cleaned, summary = clean_dataset(filtered, summary=summary)
    assert summary.flow_values_rejected == 10
    assert len(cleaned) == len(frame)  # no row lost
    assert cleaned["inlet_flow"].isna().sum() == 10


def test_missing_file_raises_a_readable_error():
    with pytest.raises(DatasetFileNotFoundError) as info:
        load_dataset("/nonexistent/path/to/data.csv")
    assert "not found" in str(info.value).lower()


def test_missing_required_column_is_named(tmp_path):
    path = tmp_path / "incomplete.csv"
    pd.DataFrame({"time": ["2023-01-01 00:00:00+00:00"], "something": [1]}).to_csv(
        path, index=False
    )
    with pytest.raises(MissingColumnError) as info:
        load_dataset(str(path))
    assert any(col in str(info.value) for col in REQUIRED_RAW_COLUMNS[1:])


def test_empty_subset_is_reported_not_silently_accepted():
    frame = _synthetic_frame()
    frame["temp_tank1_c"] = np.nan  # no matched pair anywhere
    with pytest.raises(EmptySubsetError):
        apply_unique_filter(frame)


def test_too_few_phases_raises_insufficient_data():
    frame = _synthetic_frame(8)  # only a couple of very short phases
    filtered, summary = apply_unique_filter(frame)
    cleaned, summary = clean_dataset(filtered, summary=summary)
    with pytest.raises(InsufficientDataError):
        calculate_cooling_rates(cleaned, summary=summary)
