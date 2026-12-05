"""
Stage 1-2 of the pipeline: load and standardize the approved dataset.

Dataset
-------
Hansen, L. D., Rani, A., Ortiz Arroyo, D., & Durdevic, P. (2024).
"Time Series Dataset for Modeling and Forecasting of N2O in Wastewater
Treatment" (Version 4) [Data set]. Mendeley Data.
https://doi.org/10.17632/xmbxhscgpr.4 — licensed CC BY.

The file holds SCADA signals from a full-scale Danish wastewater treatment
plant (350,000 population equivalent).  Rows sit on a one-minute grid, but
each individual signal reports about every two minutes, so most cells in the
wide table are blank by design rather than by data loss.  Every signal appears
as a pair of columns: "<signal> value" and "<signal> quality".

Only the columns this research needs are read, which keeps memory and load
time reasonable on a 246 MB file.  The original file is never modified.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from analysis.errors import (
    ConversionError,
    DatasetFileNotFoundError,
    MissingColumnError,
)

# --- Column contract -------------------------------------------------
# Raw SCADA names mapped to the short analysis names used from here on.

TIME_COLUMN = "time"

COLUMN_MAP: dict[str, str] = {
    "BIOLOGY.LINE 3 TANK 1.TEMPERATURE value": "temp_tank1_c",
    "BIOLOGY.LINE 3 TANK 1.TEMPERATURE quality": "temp_tank1_quality",
    "BIOLOGY.LINE 3 TANK 2.TEMPERATURE value": "temp_tank2_c",
    "BIOLOGY.LINE 3 TANK 2.TEMPERATURE quality": "temp_tank2_quality",
    "BIOLOGY.LINE 3.PROCESSPHASE.OUTLET TANK value": "outlet_tank",
    "BIOLOGY.LINE 3.PROCESSPHASE.OUTLET TANK quality": "outlet_tank_quality",
    "BIOLOGY.LINE 3.PROCESSPHASE.INLET TANK value": "inlet_tank",
    "BIOLOGY.LINE 3.PROCESSPHASE.INLET TANK quality": "inlet_tank_quality",
    "INLET.Q value": "inlet_flow",
    "INLET.Q quality": "inlet_flow_quality",
}

# Columns without which the research question cannot be answered at all.
REQUIRED_RAW_COLUMNS: tuple[str, ...] = (
    TIME_COLUMN,
    "BIOLOGY.LINE 3 TANK 1.TEMPERATURE value",
    "BIOLOGY.LINE 3 TANK 2.TEMPERATURE value",
    "BIOLOGY.LINE 3.PROCESSPHASE.OUTLET TANK value",
)

# Units, carried through to every table, axis label and caption.
UNITS: dict[str, str] = {
    "temp_tank1_c": "degrees Celsius",
    "temp_tank2_c": "degrees Celsius",
    "effluent_temp_c": "degrees Celsius",
    "inlet_flow": "cubic metres per hour (as reported)",
    "cooling_rate_c_per_min": "degrees Celsius per minute",
    "delta_t_min": "minutes",
    "temp_drop_c": "degrees Celsius",
}


@dataclass
class LoadReport:
    """Traceable record of what loading and standardization did.

    Every number here is counted from the data, never assumed, and is what
    the dashboard's cleaning summary displays.
    """

    source_path: str = ""
    file_size_bytes: int = 0
    original_row_count: int = 0
    columns_in_file: int = 0
    columns_loaded: list[str] = field(default_factory=list)
    time_parse_failures: int = 0
    numeric_conversion_failures: dict[str, int] = field(default_factory=dict)
    missing_value_counts: dict[str, int] = field(default_factory=dict)
    first_timestamp: str | None = None
    last_timestamp: str | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_path": self.source_path,
            "file_size_bytes": self.file_size_bytes,
            "original_row_count": self.original_row_count,
            "columns_in_file": self.columns_in_file,
            "columns_loaded": self.columns_loaded,
            "time_parse_failures": self.time_parse_failures,
            "numeric_conversion_failures": self.numeric_conversion_failures,
            "missing_value_counts": self.missing_value_counts,
            "first_timestamp": self.first_timestamp,
            "last_timestamp": self.last_timestamp,
            "notes": self.notes,
        }


def _count_data_rows(path: str) -> int:
    """Count rows in the original file without loading it into memory.

    Needed for the cleaning summary's 'original row count', which must
    describe the file as delivered, not the subset that was read.
    """
    total = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            total += chunk.count(b"\n")
    # Subtract the header; a file not ending in a newline loses no row because
    # the final partial line was still counted by the caller's data.
    return max(total - 1, 0)


def load_dataset(path: str, *, columns: dict[str, str] | None = None) -> tuple[pd.DataFrame, LoadReport]:
    """Read the approved dataset from disk.

    Returns the raw (unfiltered, unrenamed-but-selected) frame together with a
    LoadReport.  Raises DatasetFileNotFoundError or MissingColumnError with a
    readable message rather than letting pandas raise something opaque.
    """
    column_map = COLUMN_MAP if columns is None else columns
    report = LoadReport(source_path=path)

    if not os.path.isfile(path):
        raise DatasetFileNotFoundError(
            "The approved dataset file was not found.",
            detail=f"expected at {path}; see the README for how to download it",
        )

    report.file_size_bytes = os.path.getsize(path)

    # Read the header alone first, so a missing column is reported before
    # spending a minute parsing 246 MB.
    try:
        header = pd.read_csv(path, nrows=0)
    except Exception as exc:  # pragma: no cover - unreadable/corrupt file
        raise ConversionError(
            "The dataset file could not be read as CSV.", detail=str(exc)
        ) from exc

    available = list(header.columns)
    report.columns_in_file = len(available)

    missing = [c for c in REQUIRED_RAW_COLUMNS if c not in available]
    if missing:
        raise MissingColumnError(missing, available=available)

    # Read only what the research needs; skip mapped columns the file lacks.
    wanted = [TIME_COLUMN] + [c for c in column_map if c in available]
    absent = [c for c in column_map if c not in available]
    if absent:
        report.notes.append(
            f"{len(absent)} optional column(s) not present in this file and skipped: "
            + ", ".join(absent)
        )

    try:
        frame = pd.read_csv(path, usecols=wanted, low_memory=False)
    except Exception as exc:  # pragma: no cover
        raise ConversionError(
            "The dataset file could not be parsed.", detail=str(exc)
        ) from exc

    report.original_row_count = _count_data_rows(path)
    report.columns_loaded = list(frame.columns)
    return frame, report


def validate_dataset(frame: pd.DataFrame, report: LoadReport | None = None) -> LoadReport:
    """Stage 1 check: confirm the required columns survived the read and that
    the frame is not empty.  Counts missing values per column for the summary."""
    report = report or LoadReport()

    if frame.empty:
        raise ConversionError(
            "The dataset was read successfully but contains no rows.",
            detail="nothing to analyse",
        )

    missing = [c for c in REQUIRED_RAW_COLUMNS if c not in frame.columns]
    if missing:
        raise MissingColumnError(missing, available=list(frame.columns))

    report.missing_value_counts = {
        str(col): int(frame[col].isna().sum()) for col in frame.columns
    }
    return report


def standardize_data(
    frame: pd.DataFrame, report: LoadReport | None = None
) -> tuple[pd.DataFrame, LoadReport]:
    """Stage 2: rename to analysis names, parse timestamps, coerce numerics.

    Conversion failures are counted, not hidden.  Nothing is dropped here —
    dropping happens in clean_dataset(), so the counts stay traceable.
    """
    report = report or LoadReport()
    out = frame.rename(columns=COLUMN_MAP).copy()

    # --- Timestamps ---------------------------------------------------
    # The file carries mixed UTC offsets (+02:00 summer, +01:00 winter), so
    # parse as UTC then convert once to a single fixed zone.  Doing otherwise
    # yields an object column of mixed-offset timestamps that cannot be sorted
    # or differenced reliably.
    raw_time = out[TIME_COLUMN]
    parsed = pd.to_datetime(raw_time, errors="coerce", utc=True)
    report.time_parse_failures = int(parsed.isna().sum() - raw_time.isna().sum())
    if report.time_parse_failures < 0:
        report.time_parse_failures = int(parsed.isna().sum())
    out["timestamp_utc"] = parsed
    out["timestamp_local"] = parsed.dt.tz_convert("Europe/Copenhagen")

    if parsed.notna().any():
        report.first_timestamp = str(parsed.min())
        report.last_timestamp = str(parsed.max())

    # --- Numerics -----------------------------------------------------
    numeric_columns = [
        "temp_tank1_c",
        "temp_tank2_c",
        "inlet_flow",
        "outlet_tank",
        "inlet_tank",
        "temp_tank1_quality",
        "temp_tank2_quality",
        "outlet_tank_quality",
        "inlet_tank_quality",
        "inlet_flow_quality",
    ]
    failures: dict[str, int] = {}
    for col in numeric_columns:
        if col not in out.columns:
            continue
        before_na = int(out[col].isna().sum())
        converted = pd.to_numeric(out[col], errors="coerce")
        after_na = int(converted.isna().sum())
        if after_na > before_na:
            failures[col] = after_na - before_na
        out[col] = converted
    report.numeric_conversion_failures = failures

    # Tank identifiers are whole numbers; keep them nullable so a blank stays
    # blank instead of silently becoming 0.
    for col in ("outlet_tank", "inlet_tank"):
        if col in out.columns:
            out[col] = out[col].astype("Float64").round().astype("Int64")

    report.missing_value_counts = {
        str(col): int(out[col].isna().sum()) for col in out.columns
    }
    return out, report


def describe_units(name: str) -> str:
    """Unit string for a column, for labels and captions."""
    return UNITS.get(name, "unitless")
