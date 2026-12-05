"""
Stages 3, 4 and 6: the unique filter, cleaning, and the cooling-rate
calculation that this research is built on.

Measurement structure this code relies on (verified against the real file)
------------------------------------------------------------------------
* Rows lie on a one-minute grid; each signal reports about every 2 minutes,
  so blank cells are the normal case, not data loss.
* Two temperature sensors measure the wastewater in Tank 1 and Tank 2 of
  biological line 3 — two matched locations on the SAME process stream.
* "outlet_tank" states, at each timestamp, which of the two tanks the treated
  wastewater is leaving from (1 or 2).  That is what makes it possible to
  identify an effluent temperature from the data instead of assuming one.
* "inlet_tank" states which tank receives the inflow.

Two distinct quantities are produced, and they are deliberately NOT the same
thing:

1. cooling_rate_c_per_min — a true rate.  Successive readings of the
   discharging tank's temperature, in chronological order, on the same
   stream:

       r = (T_initial - T_final) / dt          [degrees C per minute]

   Positive means the effluent cooled; negative means it warmed.

2. temp_drop_c — a matched-location difference, in degrees C, NOT a rate:

       dT = T(inlet tank) - T(outlet tank)

   This is reported as a temperature change only.  It is not divided by a
   time because the hydraulic retention time between the two tanks is not
   documented in the dataset, and dividing a spatial difference by an
   invented time would be fabricating a measurement.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from analysis.errors import EmptySubsetError, InsufficientDataError, MissingColumnError

# --- Unique filter definition ----------------------------------------
# These constants ARE the approved unique filter.  They are applied
# programmatically below; the dashboard reads them from here so that the
# displayed filter and the executed filter cannot drift apart.

FILTER_LINE = "BIOLOGY LINE 3"
FILTER_VALID_OUTLET_TANKS = (1, 2)
FILTER_GOOD_QUALITY_FLAG = 0.0  # observed flag for an accepted reading
FILTER_MIN_TEMP_C = 0.0         # liquid wastewater; below this is implausible
FILTER_MAX_TEMP_C = 45.0        # above this is implausible for this plant

# Consecutive readings further apart than this are treated as a break in the
# series rather than one long interval, so no rate is computed across a gap.
MAX_GAP_MINUTES = 6.0
MIN_GAP_MINUTES = 0.5


# A discharge phase is a run of consecutive readings during which the SAME
# tank is discharging, with no break longer than MAX_GAP_MINUTES.  It is the
# unit of observation for the cooling-rate analysis, because it is the longest
# interval over which the dataset guarantees one identified effluent stream.
MIN_PHASE_DURATION_MIN = 10.0   # shorter phases cannot show a thermal trend
MIN_PHASE_READINGS = 5          # need several real readings, not two

# Season grouping, used as the second comparison. Northern-hemisphere plant.
COOLING_SEASON_MONTHS = (9, 10, 11, 12, 1, 2)
WARMING_SEASON_MONTHS = (3, 4, 5, 6, 7, 8)
COOLING_SEASON_LABEL = "Cooling season (Sep-Feb)"
WARMING_SEASON_LABEL = "Warming season (Mar-Aug)"


@dataclass
class CleaningSummary:
    """Row-by-row account of what the filter and cleaning did.

    Every field is counted from the data.  Nothing here is estimated, and no
    observation is discarded without being counted first.
    """

    original_row_count: int = 0
    rows_after_required_columns: int = 0
    rows_removed_no_timestamp: int = 0
    rows_removed_period_filter: int = 0
    rows_removed_invalid_outlet_tank: int = 0
    rows_removed_no_temperature: int = 0
    rows_removed_bad_quality: int = 0
    rows_removed_implausible_temperature: int = 0
    duplicate_timestamps_removed: int = 0
    rows_retained: int = 0
    flow_values_rejected: int = 0
    phases_identified: int = 0
    phases_rejected_short: int = 0
    phases_analysed: int = 0
    filter_period_start: str | None = None
    filter_period_end: str | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)

    def record(self, stage: str, description: str, rows_in: int, rows_out: int) -> None:
        self.steps.append(
            {
                "stage": stage,
                "description": description,
                "rows_in": int(rows_in),
                "rows_out": int(rows_out),
                "rows_removed": int(rows_in - rows_out),
            }
        )

    def as_dict(self) -> dict[str, Any]:
        data = {k: v for k, v in self.__dict__.items() if k != "steps"}
        data["steps"] = self.steps
        return data


def _require(frame: pd.DataFrame, columns: list[str]) -> None:
    """Fail with a readable message if a needed column is absent."""
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise MissingColumnError(missing, available=list(frame.columns))


def apply_unique_filter(
    frame: pd.DataFrame,
    *,
    period_start: str | pd.Timestamp | None = None,
    period_end: str | pd.Timestamp | None = None,
    summary: CleaningSummary | None = None,
) -> tuple[pd.DataFrame, CleaningSummary]:
    """Stage 3 - the approved unique filter.

    Retains only observations that can actually support a cooling-rate
    analysis of one identified process stream:

      1. biological line 3, the only line carrying temperature sensors here;
      2. an operating period in which BOTH tank temperature sensors report;
      3. a stated discharging tank (1 or 2).

    Condition 2 excludes the start of the record, where both temperature
    sensors are empty throughout; condition 3 excludes rows where the plant
    reports outlet tank 0, which identifies no stream.  Both are documented
    data-availability conditions, not conveniences.
    """
    summary = summary or CleaningSummary()
    _require(frame, ["timestamp_utc", "temp_tank1_c", "temp_tank2_c", "outlet_tank"])

    work = frame.copy()
    summary.rows_after_required_columns = len(work)

    before = len(work)
    work = work[work["timestamp_utc"].notna()]
    summary.rows_removed_no_timestamp = before - len(work)
    summary.record(
        "filter", "Rows with an unparseable or missing timestamp", before, len(work)
    )

    both_report = work["temp_tank1_c"].notna() & work["temp_tank2_c"].notna()
    if not both_report.any():
        raise EmptySubsetError(
            "No observation in this dataset has both tank temperature readings.",
            detail="the cooling analysis needs matched locations on one stream",
        )

    derived_start = work.loc[both_report, "timestamp_utc"].min()
    derived_end = work.loc[both_report, "timestamp_utc"].max()
    start = pd.Timestamp(period_start, tz="UTC") if period_start else derived_start
    end = pd.Timestamp(period_end, tz="UTC") if period_end else derived_end

    before = len(work)
    work = work[(work["timestamp_utc"] >= start) & (work["timestamp_utc"] <= end)]
    summary.rows_removed_period_filter = before - len(work)
    summary.filter_period_start = str(start)
    summary.filter_period_end = str(end)
    summary.record(
        "filter",
        f"Rows outside the approved operating period {start} to {end}; the "
        "period begins at the first observation where both tank temperature "
        "sensors report",
        before,
        len(work),
    )

    before = len(work)
    work = work[work["outlet_tank"].isin(FILTER_VALID_OUTLET_TANKS)]
    summary.rows_removed_invalid_outlet_tank = before - len(work)
    summary.record(
        "filter",
        "Rows where the discharging tank is not reported as 1 or 2, so no "
        "effluent stream can be identified",
        before,
        len(work),
    )

    if work.empty:
        raise EmptySubsetError(
            "The unique filter retained no observations.",
            detail="widen the operating period or check the dataset file",
        )
    return work, summary


def clean_dataset(
    frame: pd.DataFrame, *, summary: CleaningSummary | None = None
) -> tuple[pd.DataFrame, CleaningSummary]:
    """Stage 4 - cleaning, with every removal counted.

    Justified rules, in order:
      * an observation needs BOTH tank temperatures, to be a matched pair;
      * a reading whose quality flag is not the accepted value is dropped;
      * a physically implausible temperature is dropped as invalid;
      * genuine duplicate timestamps are collapsed, keeping the first;
      * a rejected inflow reading is blanked, not the whole row, because the
        temperatures in that row are still valid observations.

    Missing values are never filled in.  Interpolating a temperature would
    manufacture an observation, and every cooling rate here is computed from
    two real readings or not at all.

    Why quality flag 0 is treated as the accepted value: in this dataset the
    readings flagged 1 occupy a single confined period, have a much narrower
    spread than the flagged-0 readings, and every negative inflow value in the
    whole file carries flag 1.  That is the behaviour of a reject flag, and it
    is evidence from the data rather than an assumption about the convention.
    """
    summary = summary or CleaningSummary()
    _require(frame, ["timestamp_utc", "temp_tank1_c", "temp_tank2_c", "outlet_tank"])
    work = frame.copy()

    before = len(work)
    work = work[work["temp_tank1_c"].notna() & work["temp_tank2_c"].notna()]
    summary.rows_removed_no_temperature = before - len(work)
    summary.record(
        "clean",
        "Rows missing one or both tank temperature readings; not interpolated, "
        "because a filled value would be a manufactured observation",
        before,
        len(work),
    )

    quality_columns = [
        c for c in ("temp_tank1_quality", "temp_tank2_quality") if c in work.columns
    ]
    if quality_columns:
        before = len(work)
        accepted = pd.Series(True, index=work.index)
        for col in quality_columns:
            accepted &= work[col].isna() | (work[col] == FILTER_GOOD_QUALITY_FLAG)
        work = work[accepted]
        summary.rows_removed_bad_quality = before - len(work)
        summary.record(
            "clean",
            "Rows where a temperature reading carries a quality flag other "
            f"than {FILTER_GOOD_QUALITY_FLAG:g}",
            before,
            len(work),
        )

    before = len(work)
    plausible = pd.Series(True, index=work.index)
    for col in ("temp_tank1_c", "temp_tank2_c"):
        plausible &= work[col].between(FILTER_MIN_TEMP_C, FILTER_MAX_TEMP_C)
    flagged = work[~plausible]
    work = work[plausible]
    summary.rows_removed_implausible_temperature = before - len(work)
    summary.record(
        "clean",
        f"Rows with a tank temperature outside {FILTER_MIN_TEMP_C:g}-"
        f"{FILTER_MAX_TEMP_C:g} degrees C, not physically plausible for "
        "liquid wastewater at this plant",
        before,
        len(work),
    )
    if not flagged.empty:
        summary.steps[-1]["examples"] = [
            {
                "timestamp": str(row.timestamp_utc),
                "temp_tank1_c": float(row.temp_tank1_c),
                "temp_tank2_c": float(row.temp_tank2_c),
            }
            for row in flagged.head(5).itertuples()
        ]

    work = work.sort_values("timestamp_utc", kind="mergesort")
    before = len(work)
    work = work.drop_duplicates(subset=["timestamp_utc"], keep="first")
    summary.duplicate_timestamps_removed = before - len(work)
    summary.record(
        "clean", "Duplicate records sharing one timestamp (first kept)", before, len(work)
    )

    # Inflow: blank the value, keep the row.
    if "inlet_flow" in work.columns:
        reject = work["inlet_flow"].notna() & (work["inlet_flow"] < 0)
        if "inlet_flow_quality" in work.columns:
            reject |= work["inlet_flow"].notna() & (
                work["inlet_flow_quality"].notna()
                & (work["inlet_flow_quality"] != FILTER_GOOD_QUALITY_FLAG)
            )
        summary.flow_values_rejected = int(reject.sum())
        work.loc[reject, "inlet_flow"] = np.nan
        summary.record(
            "clean",
            "Inflow readings blanked as invalid (negative rate, or a quality "
            "flag other than the accepted value); the row's temperatures are "
            "kept because they remain valid observations",
            summary.flow_values_rejected,
            0,
        )

    summary.rows_retained = len(work)
    if work.empty:
        raise EmptySubsetError(
            "Cleaning removed every observation.",
            detail="review the quality-flag and plausibility rules",
        )
    return work.reset_index(drop=True), summary


def _effluent_temperature(frame: pd.DataFrame) -> pd.Series:
    """Temperature of the tank the wastewater is actually leaving from.

    This is the step that turns two tank sensors into an effluent temperature,
    using the plant's own outlet-tank signal rather than an assumption about
    which tank discharges.
    """
    return pd.Series(
        np.where(frame["outlet_tank"] == 1, frame["temp_tank1_c"], frame["temp_tank2_c"]),
        index=frame.index,
        dtype="float64",
    )


def _inlet_temperature(frame: pd.DataFrame) -> pd.Series:
    """Temperature of the tank receiving the inflow, where that is reported.

    Where "inlet_tank" is absent the other tank of the pair is used, since the
    line has exactly two tanks and one of them is the outlet.
    """
    if "inlet_tank" in frame.columns and frame["inlet_tank"].notna().any():
        return pd.Series(
            np.where(frame["inlet_tank"] == 1, frame["temp_tank1_c"], frame["temp_tank2_c"]),
            index=frame.index,
            dtype="float64",
        )
    return pd.Series(
        np.where(frame["outlet_tank"] == 1, frame["temp_tank2_c"], frame["temp_tank1_c"]),
        index=frame.index,
        dtype="float64",
    )


def label_season(month: int) -> str:
    """Documented half-year grouping used as the second comparison."""
    return COOLING_SEASON_LABEL if month in COOLING_SEASON_MONTHS else WARMING_SEASON_LABEL


def identify_discharge_phases(
    frame: pd.DataFrame, *, summary: CleaningSummary | None = None
) -> tuple[pd.DataFrame, CleaningSummary]:
    """Split the cleaned series into discharge phases.

    A new phase starts whenever the discharging tank changes, or whenever the
    gap to the previous reading exceeds MAX_GAP_MINUTES (a break in the
    record).  Phase boundaries therefore come from the plant's own phase
    signal and from real timestamp gaps - never from a fixed window imposed
    on the data.
    """
    summary = summary or CleaningSummary()
    _require(frame, ["timestamp_utc", "outlet_tank"])

    work = frame.sort_values("timestamp_utc", kind="mergesort").reset_index(drop=True)
    work["effluent_temp_c"] = _effluent_temperature(work)
    work["inlet_temp_c"] = _inlet_temperature(work)
    # Matched-location difference across the tank pair: a CHANGE, not a rate.
    work["temp_drop_c"] = work["inlet_temp_c"] - work["effluent_temp_c"]

    gap_minutes = work["timestamp_utc"].diff().dt.total_seconds() / 60.0
    work["gap_min"] = gap_minutes
    tank_changed = work["outlet_tank"] != work["outlet_tank"].shift(1)
    new_phase = tank_changed | (gap_minutes > MAX_GAP_MINUTES) | gap_minutes.isna()
    work["phase_id"] = new_phase.cumsum().astype("int64")

    summary.phases_identified = int(work["phase_id"].nunique())
    return work, summary


def calculate_cooling_rates(
    frame: pd.DataFrame, *, summary: CleaningSummary | None = None
) -> tuple[pd.DataFrame, pd.DataFrame, CleaningSummary]:
    """Stage 6 - the cooling-rate calculation.

    Returns (observations, phases, summary).

    One cooling rate is produced per discharge phase:

        r = (T_initial - T_final) / dt        [degrees C per minute]

    where T_initial and T_final are the first and last real readings of that
    phase, and dt is the measured elapsed time between them.  Positive means
    the effluent cooled over the phase; negative means it warmed.

    A phase is analysed only if it lasted at least MIN_PHASE_DURATION_MIN and
    contains at least MIN_PHASE_READINGS readings.  Shorter phases cannot show
    a thermal trend, and a rate taken from two readings a few minutes apart is
    dominated by the sensor's update cadence rather than by the process - in
    this dataset consecutive 2-minute readings are frequently identical
    because the signal has not refreshed, which is why the phase is the unit
    of observation rather than the raw 2-minute interval.
    """
    summary = summary or CleaningSummary()
    observations, summary = identify_discharge_phases(frame, summary=summary)

    grouped = observations.groupby("phase_id", sort=True)
    phases = grouped.agg(
        outlet_tank=("outlet_tank", "first"),
        readings=("effluent_temp_c", "size"),
        start_time=("timestamp_utc", "first"),
        end_time=("timestamp_utc", "last"),
        initial_temp_c=("effluent_temp_c", "first"),
        final_temp_c=("effluent_temp_c", "last"),
        mean_temp_c=("effluent_temp_c", "mean"),
        min_temp_c=("effluent_temp_c", "min"),
        max_temp_c=("effluent_temp_c", "max"),
        mean_temp_drop_c=("temp_drop_c", "mean"),
    )
    if "inlet_flow" in observations.columns:
        phases["mean_inlet_flow"] = grouped["inlet_flow"].mean()

    phases["duration_min"] = (
        phases["end_time"] - phases["start_time"]
    ).dt.total_seconds() / 60.0

    usable = (phases["duration_min"] >= MIN_PHASE_DURATION_MIN) & (
        phases["readings"] >= MIN_PHASE_READINGS
    )
    summary.phases_rejected_short = int((~usable).sum())
    summary.record(
        "cooling rate",
        f"Discharge phases shorter than {MIN_PHASE_DURATION_MIN:g} minutes or "
        f"with fewer than {MIN_PHASE_READINGS} readings, which cannot show a "
        "thermal trend",
        summary.phases_identified,
        int(usable.sum()),
    )
    phases = phases[usable].copy()

    # The cooling rate itself.
    phases["temperature_change_c"] = phases["initial_temp_c"] - phases["final_temp_c"]
    phases["cooling_rate_c_per_min"] = (
        phases["temperature_change_c"] / phases["duration_min"]
    )
    # Same quantity in a more readable unit for the dashboard; not a new result.
    phases["cooling_rate_c_per_hour"] = phases["cooling_rate_c_per_min"] * 60.0

    phases["comparison_group"] = phases["outlet_tank"].map(
        {1: "Tank 1 discharging", 2: "Tank 2 discharging"}
    )
    phases["season_group"] = phases["start_time"].dt.month.map(label_season)
    phases["month"] = phases["start_time"].dt.strftime("%Y-%m")

    summary.phases_analysed = len(phases)
    if summary.phases_analysed < 3:
        raise InsufficientDataError("cooling rates", summary.phases_analysed, 3)

    phases = phases.reset_index()
    observations = observations.merge(
        phases[["phase_id", "cooling_rate_c_per_min", "comparison_group", "season_group"]],
        on="phase_id",
        how="left",
    )
    return observations, phases, summary
