"""
The pipeline runner: stages 1-8 in order, with results exported to disk.

This module is what the Flask dashboard's "Run analysis" action calls, and it
is also runnable on its own:

    python -m analysis.pipeline

Separating it this way is deliberate.  Nothing in the analysis depends on a
web request, so the reported numbers can be reproduced and tested without the
application running.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import numpy as np
import pandas as pd

from analysis.cooling_rates import (
    COOLING_SEASON_LABEL,
    FILTER_GOOD_QUALITY_FLAG,
    FILTER_MAX_TEMP_C,
    FILTER_MIN_TEMP_C,
    FILTER_VALID_OUTLET_TANKS,
    MAX_GAP_MINUTES,
    MIN_PHASE_DURATION_MIN,
    MIN_PHASE_READINGS,
    WARMING_SEASON_LABEL,
    apply_unique_filter,
    calculate_cooling_rates,
    clean_dataset,
)
from analysis.data_loader import (
    UNITS,
    load_dataset,
    standardize_data,
    validate_dataset,
)
from analysis.statistics import (
    DDOF,
    SKEWNESS_DEFINITION,
    VARIANCE_DEFINITION,
    calculate_correlations,
    calculate_descriptive_statistics,
    compare_groups,
    detect_outliers,
)
from analysis.visualizations import (
    generate_animated_visualizations,
    generate_static_visualizations,
)

DATASET_CITATION = (
    "Hansen, L. D., Rani, A., Ortiz Arroyo, D., & Durdevic, P. (2024). "
    "Time Series Dataset for Modeling and Forecasting of N2O in Wastewater "
    "Treatment (Version 4) [Data set]. Mendeley Data. "
    "https://doi.org/10.17632/xmbxhscgpr.4"
)
DATASET_LICENCE = "CC BY - reuse and redistribution permitted with attribution"
DATASET_URL = "https://data.mendeley.com/datasets/xmbxhscgpr/1"

# A preview of the cleaned data for the dataset explorer.
PREVIEW_ROWS = 200
PREVIEW_COLUMNS = [
    "timestamp_local",
    "outlet_tank",
    "temp_tank1_c",
    "temp_tank2_c",
    "effluent_temp_c",
    "inlet_temp_c",
    "temp_drop_c",
    "inlet_flow",
    "phase_id",
    "comparison_group",
]


def describe_unique_filter() -> dict[str, Any]:
    """The filter, described from the constants that actually implement it.

    Reading this from the same constants the code uses means the documented
    filter and the executed filter cannot drift apart.
    """
    return {
        "subset_name": "Biological line 3, matched tank pair, identified discharge phases",
        "conditions": [
            "Biological line 3 only - the only line in this dataset carrying "
            "wastewater temperature sensors.",
            "Both tank temperature sensors must report a value in the same "
            "record, so the two locations are a matched pair.",
            "The operating period begins at the first record where both "
            "temperature sensors report, which excludes the start of the "
            "file where they are empty throughout.",
            f"The discharging tank must be reported as one of "
            f"{FILTER_VALID_OUTLET_TANKS}; records reporting tank 0 identify "
            "no effluent stream and are excluded.",
            f"Temperature readings must carry quality flag "
            f"{FILTER_GOOD_QUALITY_FLAG:g}.",
            f"Temperatures must lie between {FILTER_MIN_TEMP_C:g} and "
            f"{FILTER_MAX_TEMP_C:g} degrees C to be physically plausible.",
            f"A discharge phase must last at least {MIN_PHASE_DURATION_MIN:g} "
            f"minutes and contain at least {MIN_PHASE_READINGS} readings.",
            f"A gap longer than {MAX_GAP_MINUTES:g} minutes between readings "
            "ends a phase, so no rate spans a break in the record.",
        ],
        "rationale": (
            "The filter exists to guarantee that every cooling rate describes "
            "one identified effluent stream over an interval that was really "
            "measured. Each condition removes records that would otherwise "
            "force an assumption about which tank was discharging, about a "
            "missing temperature, or about an unmeasured interval."
        ),
        "unit_of_observation": (
            "One discharge phase: a run of consecutive records during which "
            "the same tank discharges without a break in the record."
        ),
    }


def _json_safe(value: Any) -> Any:
    """Convert NumPy and pandas scalars so json.dump can write them."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return str(value)
    if value is pd.NaT:
        return None
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def export_analysis_results(
    results: dict[str, Any],
    phases: pd.DataFrame,
    observations: pd.DataFrame,
    *,
    processed_dir: str,
    table_dir: str,
) -> dict[str, str]:
    """Stage 8 - write the cleaned data and the numerical results to disk.

    The exported files are what make the dashboard checkable: every number on
    the page is also in one of these files, produced by the same run.
    """
    os.makedirs(processed_dir, exist_ok=True)
    os.makedirs(table_dir, exist_ok=True)
    written: dict[str, str] = {}

    phase_path = os.path.join(processed_dir, "discharge_phases.csv")
    phases.to_csv(phase_path, index=False)
    written["discharge_phases"] = phase_path

    # The cleaned observation-level subset, with the columns the analysis used.
    keep = [c for c in PREVIEW_COLUMNS + ["timestamp_utc", "season_group"] if c in observations.columns]
    clean_path = os.path.join(processed_dir, "cleaned_observations.csv")
    observations[keep].to_csv(clean_path, index=False)
    written["cleaned_observations"] = clean_path

    results_path = os.path.join(table_dir, "analysis_results.json")
    with open(results_path, "w", encoding="utf-8") as handle:
        json.dump(_json_safe(results), handle, indent=2)
    written["analysis_results"] = results_path

    # A flat descriptive-statistics table, easier to read than the JSON.
    rows = []
    for entry in results["descriptive_statistics"]:
        rows.append({k: v for k, v in entry.items() if k != "note"})
    stats_path = os.path.join(table_dir, "descriptive_statistics.csv")
    pd.DataFrame(rows).to_csv(stats_path, index=False)
    written["descriptive_statistics"] = stats_path

    group_rows = []
    for comparison in results["group_comparisons"]:
        for group in comparison["groups"]:
            row = {"grouping": comparison["group_column"], **group}
            row.pop("note", None)
            group_rows.append(row)
    groups_path = os.path.join(table_dir, "group_comparison.csv")
    pd.DataFrame(group_rows).to_csv(groups_path, index=False)
    written["group_comparison"] = groups_path

    summary_path = os.path.join(table_dir, "cleaning_summary.json")
    with open(summary_path, "w", encoding="utf-8") as handle:
        json.dump(_json_safe(results["cleaning_summary"]), handle, indent=2)
    written["cleaning_summary"] = summary_path

    return written


def run_pipeline(
    *,
    dataset_path: str,
    processed_dir: str,
    static_output_dir: str,
    animation_dir: str,
    table_dir: str,
    make_figures: bool = True,
) -> dict[str, Any]:
    """Run every stage and return the complete result set.

    The returned dictionary is the single source of truth for the dashboard,
    the exported tables and the research paper.  No statistic is computed
    anywhere else.
    """
    started = time.perf_counter()
    timings: dict[str, float] = {}

    # --- Stages 1-2: load, validate, standardize ----------------------
    mark = time.perf_counter()
    raw, load_report = load_dataset(dataset_path)
    validate_dataset(raw, load_report)
    standardized, load_report = standardize_data(raw, load_report)
    timings["load_and_standardize_s"] = time.perf_counter() - mark

    # --- Stages 3-4: filter and clean ---------------------------------
    mark = time.perf_counter()
    filtered, summary = apply_unique_filter(standardized)
    summary.original_row_count = load_report.original_row_count
    cleaned, summary = clean_dataset(filtered, summary=summary)
    timings["filter_and_clean_s"] = time.perf_counter() - mark

    # --- Stage 6a: cooling rates --------------------------------------
    mark = time.perf_counter()
    observations, phases, summary = calculate_cooling_rates(cleaned, summary=summary)
    timings["cooling_rates_s"] = time.perf_counter() - mark

    # --- Stage 5: statistics ------------------------------------------
    mark = time.perf_counter()
    descriptive = [
        calculate_descriptive_statistics(
            phases["cooling_rate_c_per_min"],
            name="cooling_rate_c_per_min",
            unit=UNITS["cooling_rate_c_per_min"],
        ),
        calculate_descriptive_statistics(
            phases["mean_temp_c"],
            name="effluent_temp_c",
            unit=UNITS["effluent_temp_c"],
        ),
        calculate_descriptive_statistics(
            phases["duration_min"], name="phase_duration_min", unit=UNITS["delta_t_min"]
        ),
        calculate_descriptive_statistics(
            phases["mean_temp_drop_c"], name="temp_drop_c", unit=UNITS["temp_drop_c"]
        ),
    ]
    if "mean_inlet_flow" in phases.columns:
        descriptive.append(
            calculate_descriptive_statistics(
                phases["mean_inlet_flow"], name="inlet_flow", unit=UNITS["inlet_flow"]
            )
        )

    outliers = [
        detect_outliers(
            phases["cooling_rate_c_per_min"],
            name="cooling_rate_c_per_min",
            unit=UNITS["cooling_rate_c_per_min"],
        ),
        detect_outliers(
            phases["mean_temp_c"], name="effluent_temp_c", unit=UNITS["effluent_temp_c"]
        ),
    ]

    correlation_units = {
        "cooling_rate_c_per_min": UNITS["cooling_rate_c_per_min"],
        "mean_temp_c": UNITS["effluent_temp_c"],
        "mean_inlet_flow": UNITS["inlet_flow"],
        "duration_min": UNITS["delta_t_min"],
    }
    pairs = [("cooling_rate_c_per_min", "mean_temp_c")]
    if "mean_inlet_flow" in phases.columns:
        pairs.append(("cooling_rate_c_per_min", "mean_inlet_flow"))
    pairs.append(("cooling_rate_c_per_min", "duration_min"))
    correlations = calculate_correlations(phases, pairs, units=correlation_units)

    comparisons = [
        compare_groups(
            phases,
            value_column="cooling_rate_c_per_min",
            group_column="comparison_group",
            unit=UNITS["cooling_rate_c_per_min"],
        ),
        compare_groups(
            phases,
            value_column="cooling_rate_c_per_min",
            group_column="season_group",
            unit=UNITS["cooling_rate_c_per_min"],
        ),
    ]
    timings["statistics_s"] = time.perf_counter() - mark

    # --- Stage 6b: figures --------------------------------------------
    static_figures: list[dict[str, Any]] = []
    animations: list[dict[str, Any]] = []
    if make_figures:
        mark = time.perf_counter()
        static_figures = generate_static_visualizations(
            observations, phases, static_output_dir
        )
        animations = generate_animated_visualizations(
            observations, phases, animation_dir
        )
        timings["visualizations_s"] = time.perf_counter() - mark

    # --- Thermal monitoring panel -------------------------------------
    rates = phases["cooling_rate_c_per_min"].dropna()
    thermal = {
        "observation_window_start": str(phases["start_time"].min()),
        "observation_window_end": str(phases["end_time"].max()),
        "initial_temperature_c": float(
            phases.sort_values("start_time")["initial_temp_c"].iloc[0]
        ),
        "final_temperature_c": float(
            phases.sort_values("end_time")["final_temp_c"].iloc[-1]
        ),
        "lowest_effluent_temperature_c": float(phases["min_temp_c"].min()),
        "highest_effluent_temperature_c": float(phases["max_temp_c"].max()),
        "mean_cooling_rate_c_per_min": float(rates.mean()),
        "median_cooling_rate_c_per_min": float(rates.median()),
        "highest_cooling_rate_c_per_min": float(rates.max()),
        "lowest_cooling_rate_c_per_min": float(rates.min()),
        "mean_cooling_rate_c_per_hour": float(rates.mean() * 60.0),
        "phases_that_cooled": int((rates > 0).sum()),
        "phases_that_warmed": int((rates < 0).sum()),
        "phases_unchanged": int((rates == 0).sum()),
    }

    preview_columns = [c for c in PREVIEW_COLUMNS if c in observations.columns]
    preview = observations[preview_columns].head(PREVIEW_ROWS).copy()
    for column in preview.columns:
        if pd.api.types.is_datetime64_any_dtype(preview[column]):
            preview[column] = preview[column].astype(str)

    elapsed = time.perf_counter() - started
    timings["total_s"] = elapsed

    results: dict[str, Any] = {
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "dataset": {
            "citation": DATASET_CITATION,
            "licence": DATASET_LICENCE,
            "url": DATASET_URL,
            "file": os.path.basename(dataset_path),
            "file_size_bytes": load_report.file_size_bytes,
            "original_row_count": load_report.original_row_count,
            "columns_in_file": load_report.columns_in_file,
            "columns_used": load_report.columns_loaded,
            "coverage_start": load_report.first_timestamp,
            "coverage_end": load_report.last_timestamp,
            "time_parse_failures": load_report.time_parse_failures,
            "numeric_conversion_failures": load_report.numeric_conversion_failures,
        },
        "unique_filter": describe_unique_filter(),
        "cleaning_summary": summary.as_dict(),
        "thermal_monitoring": thermal,
        "descriptive_statistics": descriptive,
        "outlier_assessment": outliers,
        "correlations": correlations,
        "group_comparisons": comparisons,
        "static_figures": static_figures,
        "animations": animations,
        "conventions": {
            "ddof": DDOF,
            "variance": VARIANCE_DEFINITION,
            "skewness": SKEWNESS_DEFINITION,
            "cooling_rate_equation": (
                "r = (T_initial - T_final) / dt, evaluated once per discharge "
                "phase, where T_initial and T_final are the first and last "
                "measured effluent temperatures of that phase and dt is the "
                "measured elapsed time between them. Positive r means the "
                "effluent cooled."
            ),
            "temperature_change_note": (
                "temp_drop_c is the inlet-tank minus outlet-tank temperature "
                "difference in degrees C. It is reported as a change, never "
                "divided by a time, because the hydraulic retention time "
                "between the two tanks is not documented in this dataset."
            ),
            "sign_convention": "Positive cooling rate = temperature decreased over time.",
            "season_groups": [COOLING_SEASON_LABEL, WARMING_SEASON_LABEL],
        },
        "timings": timings,
        "preview": {
            "columns": preview_columns,
            "rows": preview.to_dict(orient="records"),
            "row_count_shown": len(preview),
        },
    }

    written = export_analysis_results(
        results,
        phases,
        observations,
        processed_dir=processed_dir,
        table_dir=table_dir,
    )
    results["exported_files"] = written
    return results


def main() -> None:  # pragma: no cover - command-line entry point
    import config

    settings = config.resolve_config()
    results = run_pipeline(
        dataset_path=os.path.join(settings.DATA_ORIGINAL_DIR, settings.DATASET_FILENAME),
        processed_dir=settings.DATA_PROCESSED_DIR,
        static_output_dir=settings.OUTPUT_STATIC_DIR,
        animation_dir=settings.OUTPUT_ANIMATION_DIR,
        table_dir=settings.OUTPUT_TABLE_DIR,
    )
    summary = results["cleaning_summary"]
    thermal = results["thermal_monitoring"]
    print("Pipeline complete in %.2f s" % results["timings"]["total_s"])
    print("  original rows      : {:,}".format(summary["original_row_count"]))
    print("  rows retained      : {:,}".format(summary["rows_retained"]))
    print("  phases identified  : {:,}".format(summary["phases_identified"]))
    print("  phases analysed    : {:,}".format(summary["phases_analysed"]))
    print("  mean cooling rate  : {:+.6f} deg C/min".format(
        thermal["mean_cooling_rate_c_per_min"]))
    for name, path in results["exported_files"].items():
        print("  exported {:24s} {}".format(name, path))


if __name__ == "__main__":  # pragma: no cover
    main()
