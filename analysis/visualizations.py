"""
Stage 6: figures and animations, all generated from the analysed data.

Nothing here invents a series.  Every figure is drawn from the frames the
pipeline produced, so a figure cannot disagree with the numbers on the
dashboard or in the paper.

Three static graphs (PNG):
  1. cooling_curve.png        line plot - effluent temperature against
                              elapsed time within a discharge phase
  2. rate_distribution.png    histogram of the cooling rates, with mean and
                              median reference lines
  3. rate_comparison.png      boxplots of cooling rate by comparison group

Two animations (self-contained HTML, Plotly, with Play and Pause):
  A. temperature_progression.html   chronological reveal of the daily mean
                                    effluent temperature, frame = month
  B. rate_evolution.html            cooling-rate distribution per month,
                                    frame = month

The two animations answer different questions - one shows the effluent
temperature itself advancing through time, the other shows how the
distribution of the derived cooling rate changes between months - so they are
not two renderings of one idea.
"""

from __future__ import annotations

import os
from typing import Any

import matplotlib

matplotlib.use("Agg")  # no display needed; required for a web server
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from analysis.errors import InsufficientDataError

# Industrial thermal palette, shared with the dashboard CSS.
NAVY = "#0b1b2b"
CHARCOAL = "#1c2733"
CYAN = "#22d3ee"
ELECTRIC = "#3b82f6"
TEAL = "#2dd4bf"
AMBER = "#f59e0b"
LIGHT = "#e8eef4"
GRID = "#2b3947"

RATE_UNIT = "degrees C per minute"
TEMP_UNIT = "degrees C"

GROUP_COLOURS = {
    "Tank 1 discharging": CYAN,
    "Tank 2 discharging": ELECTRIC,
    "Cooling season (Sep-Feb)": ELECTRIC,
    "Warming season (Mar-Aug)": AMBER,
}


def _style_axes(ax: "matplotlib.axes.Axes") -> None:
    ax.set_facecolor(CHARCOAL)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color(GRID)
    ax.tick_params(colors=LIGHT, labelsize=9)
    ax.xaxis.label.set_color(LIGHT)
    ax.yaxis.label.set_color(LIGHT)
    ax.title.set_color(LIGHT)


def _new_figure(width: float = 10.0, height: float = 5.6):
    fig, ax = plt.subplots(figsize=(width, height), dpi=130)
    fig.patch.set_facecolor(NAVY)
    _style_axes(ax)
    return fig, ax


def _save(fig, path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    return path


# ---------------------------------------------------------------- static 1
def plot_cooling_curve(
    observations: pd.DataFrame, phases: pd.DataFrame, output_dir: str
) -> dict[str, Any]:
    """Effluent temperature against elapsed time inside a discharge phase.

    Analysis question: how does the effluent temperature actually progress
    across a discharge phase, and does that progression differ between the
    two tanks?

    Individual phases are drawn faintly so the reader sees the real spread of
    behaviour; the two heavy lines are the mean profile of each comparison
    group, which is the comparison the figure exists to make.  Temperatures
    are shown as a change from each phase's own starting value, because the
    absolute level is dominated by the season and would hide the shape.
    """
    if phases.empty:
        raise InsufficientDataError("the cooling curve", 0, 1)

    work = observations.dropna(subset=["effluent_temp_c", "phase_id"]).copy()
    work["elapsed_min"] = work.groupby("phase_id")["timestamp_utc"].transform(
        lambda s: (s - s.min()).dt.total_seconds() / 60.0
    )
    work["temp_shift_c"] = work.groupby("phase_id")["effluent_temp_c"].transform(
        lambda s: s - s.iloc[0]
    )
    analysed = set(phases["phase_id"])
    work = work[work["phase_id"].isin(analysed)]
    work = work[work["elapsed_min"] <= 120]

    fig, ax = _new_figure()

    sample_ids = (
        phases.sort_values("duration_min", ascending=False)["phase_id"].head(120).tolist()
    )
    for phase_id in sample_ids:
        trace = work[work["phase_id"] == phase_id]
        if len(trace) < 3:
            continue
        colour = GROUP_COLOURS.get(trace["comparison_group"].iloc[0], TEAL)
        ax.plot(
            trace["elapsed_min"], trace["temp_shift_c"], color=colour, alpha=0.08, linewidth=0.8
        )

    bins = np.arange(0, 122, 2)
    work["elapsed_bin"] = pd.cut(work["elapsed_min"], bins=bins, labels=bins[:-1])
    for group, chunk in work.groupby("comparison_group", observed=True):
        profile = chunk.groupby("elapsed_bin", observed=True)["temp_shift_c"].mean()
        counts = chunk.groupby("elapsed_bin", observed=True)["temp_shift_c"].size()
        profile = profile[counts >= 30]
        if profile.empty:
            continue
        ax.plot(
            profile.index.astype(float),
            profile.to_numpy(),
            color=GROUP_COLOURS.get(str(group), TEAL),
            linewidth=2.6,
            label=f"{group} (mean of {counts.sum():,} readings)",
        )

    ax.axhline(0.0, color=LIGHT, linewidth=0.8, alpha=0.5)
    ax.set_title(
        "Effluent cooling curve: temperature change across a discharge phase\n"
        "Biological line 3, Avedore WWTP - faint lines are individual phases",
        fontsize=11,
    )
    ax.set_xlabel("Elapsed time since the start of the discharge phase (minutes)")
    ax.set_ylabel(f"Change in effluent temperature ({TEMP_UNIT})")
    legend = ax.legend(facecolor=CHARCOAL, edgecolor=GRID, fontsize=8, loc="best")
    for text in legend.get_texts():
        text.set_color(LIGHT)

    path = os.path.join(output_dir, "cooling_curve.png")
    _save(fig, path)
    return {
        "file": path,
        "title": "Effluent cooling curve",
        "question": (
            "How does effluent temperature progress across a discharge phase, "
            "and do the two tanks behave differently?"
        ),
        "phases_drawn": len(sample_ids),
    }


# ---------------------------------------------------------------- static 2
def plot_rate_distribution(phases: pd.DataFrame, output_dir: str) -> dict[str, Any]:
    """Histogram of the cooling rates with mean and median reference lines.

    Analysis question: what cooling rate is typical, and how variable is it?

    The x axis is clipped to the 1st-99th percentile so the bulk of the
    distribution is readable; the count of observations outside that window is
    stated in the caption rather than quietly dropped.
    """
    rates = phases["cooling_rate_c_per_min"].dropna().to_numpy(dtype="float64")
    if rates.size < 4:
        raise InsufficientDataError("the cooling-rate histogram", int(rates.size), 4)

    low, high = np.percentile(rates, [1, 99])
    inside = rates[(rates >= low) & (rates <= high)]
    outside = int(rates.size - inside.size)

    mean = float(np.mean(rates))
    median = float(np.median(rates))

    fig, ax = _new_figure()
    ax.hist(inside, bins=60, color=CYAN, alpha=0.85, edgecolor=NAVY, linewidth=0.5)
    ax.axvline(
        mean, color=AMBER, linewidth=2.0, linestyle="-", label=f"Mean = {mean:+.6f}"
    )
    ax.axvline(
        median, color=LIGHT, linewidth=2.0, linestyle="--", label=f"Median = {median:+.6f}"
    )
    ax.axvline(0.0, color=TEAL, linewidth=1.2, linestyle=":", label="No change")

    ax.set_title(
        f"Distribution of effluent cooling rates ({len(rates):,} discharge phases)\n"
        f"Positive = the effluent cooled; x axis clipped to the 1st-99th "
        f"percentile ({outside:,} phases outside)",
        fontsize=11,
    )
    ax.set_xlabel(f"Cooling rate ({RATE_UNIT})")
    ax.set_ylabel("Number of discharge phases")
    legend = ax.legend(facecolor=CHARCOAL, edgecolor=GRID, fontsize=8)
    for text in legend.get_texts():
        text.set_color(LIGHT)

    path = os.path.join(output_dir, "rate_distribution.png")
    _save(fig, path)
    return {
        "file": path,
        "title": "Cooling rate distribution",
        "question": "What cooling rate is typical, and how variable is it?",
        "observations": int(rates.size),
        "clipped_out": outside,
    }


# ---------------------------------------------------------------- static 3
def plot_rate_comparison(phases: pd.DataFrame, output_dir: str) -> dict[str, Any]:
    """Boxplots of cooling rate by comparison group.

    Analysis question: do cooling rates differ between the two discharging
    tanks, and between the two documented half-year periods?

    Both groupings appear on one figure so they can be read against each
    other.  Outliers are left visible rather than hidden, since they are
    retained in the analysis.
    """
    if phases.empty:
        raise InsufficientDataError("the group comparison", 0, 1)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.4), dpi=130)
    fig.patch.set_facecolor(NAVY)

    panels = [
        ("comparison_group", "By discharging tank"),
        ("season_group", "By documented half-year period"),
    ]
    summaries: dict[str, Any] = {}

    for ax, (column, heading) in zip(axes, panels):
        _style_axes(ax)
        if column not in phases.columns:
            continue
        labels, data = [], []
        for label, chunk in phases.groupby(column, observed=True):
            series = chunk["cooling_rate_c_per_min"].dropna()
            if series.empty:
                continue
            labels.append(f"{label}\n(n = {len(series):,})")
            data.append(series.to_numpy(dtype="float64"))
            summaries[str(label)] = {
                "n": int(len(series)),
                "median": float(np.median(series)),
                "mean": float(np.mean(series)),
            }
        if not data:
            continue
        box = ax.boxplot(
            data,
            tick_labels=labels,
            patch_artist=True,
            showfliers=True,
            flierprops=dict(marker=".", markersize=3, markerfacecolor=AMBER, markeredgecolor="none", alpha=0.5),
            medianprops=dict(color=LIGHT, linewidth=1.8),
            whiskerprops=dict(color=LIGHT),
            capprops=dict(color=LIGHT),
        )
        for patch, label in zip(box["boxes"], [l.split("\n")[0] for l in labels]):
            patch.set_facecolor(GROUP_COLOURS.get(label, TEAL))
            patch.set_alpha(0.75)
            patch.set_edgecolor(LIGHT)
        ax.axhline(0.0, color=TEAL, linewidth=1.0, linestyle=":")
        ax.set_title(heading, fontsize=10)
        ax.set_ylabel(f"Cooling rate ({RATE_UNIT})")
        # Whisker range only; the extreme tails would flatten the boxes.
        combined = np.concatenate(data)
        span = np.percentile(combined, [2, 98])
        pad = 0.25 * (span[1] - span[0] or 1e-6)
        ax.set_ylim(span[0] - pad, span[1] + pad)

    fig.suptitle(
        "Cooling rate by comparison group (y axis trimmed to the 2nd-98th "
        "percentile for readability)",
        color=LIGHT,
        fontsize=11,
    )
    path = os.path.join(output_dir, "rate_comparison.png")
    _save(fig, path)
    return {
        "file": path,
        "title": "Cooling rate comparison",
        "question": (
            "Do cooling rates differ between the discharging tanks, and "
            "between the two half-year periods?"
        ),
        "groups": summaries,
    }


def generate_static_visualizations(
    observations: pd.DataFrame, phases: pd.DataFrame, output_dir: str
) -> list[dict[str, Any]]:
    """Produce all three static graphs.  Returns one record per figure."""
    os.makedirs(output_dir, exist_ok=True)
    return [
        plot_cooling_curve(observations, phases, output_dir),
        plot_rate_distribution(phases, output_dir),
        plot_rate_comparison(phases, output_dir),
    ]


# ------------------------------------------------------------- animations
PLOTLY_LAYOUT = dict(
    paper_bgcolor=NAVY,
    plot_bgcolor=CHARCOAL,
    font=dict(color=LIGHT, size=12),
    xaxis=dict(gridcolor=GRID, zerolinecolor=GRID),
    yaxis=dict(gridcolor=GRID, zerolinecolor=GRID),
    # Generous top margin: the title runs to two lines and the Play/Pause
    # buttons sit between it and the plot area, so they must not overlap.
    margin=dict(l=70, r=30, t=170, b=60),
)


def _play_pause_controls(frame_ms: int = 450) -> list[dict[str, Any]]:
    """Play and Pause buttons, as the project guidelines require."""
    return [
        {
            "type": "buttons",
            "direction": "left",
            "x": 0.0,
            "y": 1.10,
            "xanchor": "left",
            "yanchor": "top",
            "bgcolor": CHARCOAL,
            "bordercolor": GRID,
            "font": {"color": LIGHT},
            "showactive": False,
            "buttons": [
                {
                    "label": "Play",
                    "method": "animate",
                    "args": [
                        None,
                        {
                            "frame": {"duration": frame_ms, "redraw": True},
                            "fromcurrent": True,
                            "transition": {"duration": 0},
                            "mode": "immediate",
                        },
                    ],
                },
                {
                    "label": "Pause",
                    "method": "animate",
                    "args": [
                        [None],
                        {
                            "frame": {"duration": 0, "redraw": False},
                            "mode": "immediate",
                            "transition": {"duration": 0},
                        },
                    ],
                },
            ],
        }
    ]


def _slider(frame_names: list[str], label: str) -> list[dict[str, Any]]:
    return [
        {
            "active": 0,
            "x": 0.08,
            "len": 0.9,
            "y": -0.08,
            "currentvalue": {
                "prefix": f"{label}: ",
                "font": {"color": CYAN, "size": 13},
            },
            "bgcolor": GRID,
            "activebgcolor": CYAN,
            "font": {"color": LIGHT, "size": 10},
            "steps": [
                {
                    "label": name,
                    "method": "animate",
                    "args": [
                        [name],
                        {
                            "frame": {"duration": 0, "redraw": True},
                            "mode": "immediate",
                            "transition": {"duration": 0},
                        },
                    ],
                }
                for name in frame_names
            ],
        }
    ]


def animate_temperature_progression(
    observations: pd.DataFrame, output_dir: str
) -> dict[str, Any]:
    """Animation A - chronological progression of the effluent temperature.

    Frame variable: calendar month (label shown on the slider).
    Each frame reveals the daily mean effluent temperature up to the end of
    that month, so pressing Play walks forward through the record in real
    chronological order.  Axis ranges are fixed across every frame, so the
    growth of the line is the only thing that changes.

    What it reveals: the annual thermal cycle of the discharged wastewater -
    the level the cooling rates are a derivative of.
    """
    work = observations.dropna(subset=["effluent_temp_c", "timestamp_utc"]).copy()

    # Restrict to observations that belong to an ANALYSED discharge phase, so
    # the animation shows the same data the statistics were computed from.
    # Without this the plot includes readings the phase rules excluded - for
    # example two isolated days inside a long outage in August 2023, whose
    # daily mean of about 6.5 deg C contradicts the surrounding summer values
    # of roughly 19-20 deg C. Those readings produced no analysable phase, so
    # they must not appear in a figure either.
    if "comparison_group" in work.columns:
        work = work[work["comparison_group"].notna()]

    if work.empty:
        raise InsufficientDataError("the temperature progression animation", 0, 1)

    daily = (
        work.set_index("timestamp_utc")["effluent_temp_c"]
        .resample("1D")
        .mean()
        .dropna()
        .reset_index()
    )
    daily.columns = ["date", "temp_c"]
    if len(daily) < 5:
        raise InsufficientDataError(
            "the temperature progression animation", len(daily), 5
        )

    daily["month"] = daily["date"].dt.strftime("%Y-%m")
    months = sorted(daily["month"].unique())

    x_range = [daily["date"].min(), daily["date"].max()]
    pad = 0.5
    y_range = [daily["temp_c"].min() - pad, daily["temp_c"].max() + pad]

    def trace_for(upto: str) -> go.Scatter:
        shown = daily[daily["month"] <= upto]
        return go.Scatter(
            x=shown["date"],
            y=shown["temp_c"],
            mode="lines",
            line=dict(color=CYAN, width=2),
            name="Daily mean effluent temperature",
            hovertemplate="%{x|%Y-%m-%d}<br>%{y:.2f} deg C<extra></extra>",
        )

    figure = go.Figure(
        data=[trace_for(months[0])],
        frames=[
            go.Frame(data=[trace_for(month)], name=month) for month in months
        ],
    )
    figure.update_layout(
        **PLOTLY_LAYOUT,
        title=dict(
            text=(
                "Animation 1 - Effluent temperature progression<br>"
                "<sub>Daily mean temperature of the discharging tank, biological "
                "line 3. Frame = calendar month; units: degrees Celsius. "
                f"{len(daily):,} days from {len(work):,} readings.</sub>"
            )
        ),
        updatemenus=_play_pause_controls(),
        sliders=_slider(months, "Month"),
        showlegend=False,
    )
    figure.update_xaxes(range=x_range, title_text="Date")
    figure.update_yaxes(
        range=y_range, title_text=f"Effluent temperature ({TEMP_UNIT})"
    )

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "temperature_progression.html")
    figure.write_html(path, include_plotlyjs=True, full_html=True, auto_play=False)
    return {
        "file": path,
        "title": "Effluent temperature progression",
        "frame_variable": "calendar month",
        "frames": len(months),
        "units": TEMP_UNIT,
        "reveals": (
            "The annual thermal cycle of the discharged wastewater, from about "
            f"{daily['temp_c'].min():.1f} to {daily['temp_c'].max():.1f} "
            "degrees C, which is the level the cooling rates differentiate."
        ),
    }


def animate_rate_evolution(phases: pd.DataFrame, output_dir: str) -> dict[str, Any]:
    """Animation B - month-by-month evolution of the cooling-rate distribution.

    Frame variable: calendar month.
    Each frame shows the distribution of the cooling rates measured in that
    month, with the running mean marked.  Unlike Animation 1, nothing
    accumulates: each frame is that month's own distribution, so Play shows
    the SHAPE of the derived quantity changing rather than a line growing.

    What it reveals: whether the spread and central tendency of the cooling
    rate shift between the warmer and colder parts of the year.
    """
    work = phases.dropna(subset=["cooling_rate_c_per_min"]).copy()
    if len(work) < 10:
        raise InsufficientDataError("the rate evolution animation", len(work), 10)

    work["month"] = work["start_time"].dt.strftime("%Y-%m")
    months = sorted(work["month"].unique())

    low, high = np.percentile(work["cooling_rate_c_per_min"], [1, 99])
    bin_size = (high - low) / 40 if high > low else 1e-6

    # A fixed y range across frames, so a taller bar always means more phases.
    tallest = 0
    for month in months:
        chunk = work.loc[work["month"] == month, "cooling_rate_c_per_min"]
        chunk = chunk[(chunk >= low) & (chunk <= high)]
        if chunk.empty:
            continue
        counts, _ = np.histogram(
            chunk, bins=np.arange(low, high + bin_size, bin_size)
        )
        tallest = max(tallest, int(counts.max()) if counts.size else 0)

    def frame_traces(month: str) -> list[go.Bar | go.Scatter]:
        chunk = work.loc[work["month"] == month, "cooling_rate_c_per_min"]
        shown = chunk[(chunk >= low) & (chunk <= high)]
        edges = np.arange(low, high + bin_size, bin_size)
        counts, _ = np.histogram(shown, bins=edges)
        centres = (edges[:-1] + edges[1:]) / 2
        season = work.loc[work["month"] == month, "season_group"]
        colour = GROUP_COLOURS.get(
            season.iloc[0] if not season.empty else "", CYAN
        )
        mean_value = float(chunk.mean()) if not chunk.empty else 0.0
        return [
            go.Bar(
                x=centres,
                y=counts,
                marker=dict(color=colour, line=dict(color=NAVY, width=0.5)),
                name=f"{month} ({len(chunk):,} phases)",
                hovertemplate="%{x:+.6f} deg C/min<br>%{y} phases<extra></extra>",
            ),
            go.Scatter(
                x=[mean_value, mean_value],
                y=[0, max(tallest, 1)],
                mode="lines",
                line=dict(color=AMBER, width=2.5, dash="solid"),
                name=f"Mean = {mean_value:+.6f}",
                hoverinfo="skip",
            ),
        ]

    figure = go.Figure(
        data=frame_traces(months[0]),
        frames=[go.Frame(data=frame_traces(m), name=m) for m in months],
    )
    figure.update_layout(
        **PLOTLY_LAYOUT,
        title=dict(
            text=(
                "Animation 2 - Cooling rate evolution by month<br>"
                "<sub>Distribution of the per-phase cooling rate within each "
                "month (not cumulative). Frame = calendar month; units: "
                "degrees Celsius per minute. Amber line = that month's mean. "
                f"{len(work):,} discharge phases in total.</sub>"
            )
        ),
        updatemenus=_play_pause_controls(600),
        sliders=_slider(months, "Month"),
        bargap=0.02,
        showlegend=True,
        legend=dict(bgcolor=CHARCOAL, bordercolor=GRID, borderwidth=1),
    )
    figure.update_xaxes(
        range=[low, high],
        title_text=f"Cooling rate ({RATE_UNIT}) - positive means the effluent cooled",
    )
    figure.update_yaxes(
        range=[0, max(tallest, 1) * 1.08], title_text="Number of discharge phases"
    )

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "rate_evolution.html")
    figure.write_html(path, include_plotlyjs=True, full_html=True, auto_play=False)
    return {
        "file": path,
        "title": "Cooling rate evolution and comparison",
        "frame_variable": "calendar month",
        "frames": len(months),
        "units": RATE_UNIT,
        "reveals": (
            "How the spread and centre of the derived cooling rate shift "
            "between the colder and warmer parts of the year."
        ),
    }


def generate_animated_visualizations(
    observations: pd.DataFrame, phases: pd.DataFrame, output_dir: str
) -> list[dict[str, Any]]:
    """Produce both animations.  Returns one record per animation."""
    os.makedirs(output_dir, exist_ok=True)
    return [
        animate_temperature_progression(observations, output_dir),
        animate_rate_evolution(phases, output_dir),
    ]
