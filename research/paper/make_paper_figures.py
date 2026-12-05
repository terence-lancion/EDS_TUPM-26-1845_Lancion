"""Generate print-quality figures for the IEEE paper.

Why this exists separately from analysis/visualizations.py: the dashboard
figures are designed for a ~1000 px wide browser panel, while the paper
renders them in a 3.5 inch IEEE column. Shrinking a 10 inch figure to 3.5
inches shrinks its 9 pt labels to about 3 pt, which is what made the first
draft unreadable. These versions are drawn at their FINAL size, so a label
set at 8 pt really is 8 pt on the printed page.

Everything is drawn from the pipeline's own exports
(data/processed/*.csv), so the paper figures and the dashboard figures
describe exactly the same analysis.

Run:  python research/paper/make_paper_figures.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

FIG = os.path.join(ROOT, "research", "figures")
PHASES = os.path.join(ROOT, "data", "processed", "discharge_phases.csv")
OBS = os.path.join(ROOT, "data", "processed", "cleaned_observations.csv")

# IEEE single-column width.
COL_IN = 3.5
DPI = 400

# Print palette: light background, dark ink. A dark dashboard theme wastes
# toner and loses contrast on paper.
INK = "#111827"
GRID = "#d4dae2"
CYAN = "#0e7490"
BLUE = "#1d4ed8"
AMBER = "#b45309"
GREY = "#6b7280"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman"],
    "font.size": 7.5,
    "axes.labelsize": 8,
    "axes.titlesize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 6.5,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.5,
    "figure.dpi": DPI,
    "savefig.dpi": DPI,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.02,
})

RATE_LABEL = "Cooling rate (°C min$^{-1}$)"


def _save(fig, name: str) -> str:
    path = os.path.join(FIG, name)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    with Image.open(path) as im:
        print(f"  {name:34s} {im.size[0]}x{im.size[1]} px")
    return path


def fig_pipeline(counts: dict) -> None:
    """Stage diagram, drawn light for print rather than reusing the dark
    dashboard styling."""
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    stages = [
        ("1  Load", f"{counts['original']:,} rows, 49 columns\nverify required columns"),
        ("2  Standardize", "parse timestamps as UTC, coerce numerics\ncount conversion failures"),
        ("3  Filter", f"line 3, both sensors, outlet tank 1 or 2\n{counts['after_period']:,} \u2192 {counts['after_tank']:,}"),
        ("4  Clean", f"matched pair, quality flag, 0\u201345 \u00b0C, de-duplicate\n{counts['after_temp']:,} \u2192 {counts['retained']:,} retained"),
        ("5  Analyze", f"{counts['phases']:,} phases \u2192 {counts['analysed']:,} analysed\nr = (T_initial \u2212 T_final) / \u0394t"),
        ("6  Visualize", "3 static graphs + 2 animations\nfrom the same analysed frames"),
        ("7  Present", "protected Flask views"),
        ("8  Export", "cleaned data, results, tables, summary"),
    ]
    fig, ax = plt.subplots(figsize=(COL_IN, 4.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, len(stages) * 1.26)
    ax.axis("off")
    ax.grid(False)
    for i, (head, bodytext) in enumerate(stages):
        y = len(stages) * 1.26 - (i + 1) * 1.26 + 0.18
        accent = AMBER if head[0] in "34" else (CYAN if head[0] == "5" else BLUE)
        ax.add_patch(FancyBboxPatch((0.15, y), 9.7, 0.94,
                     boxstyle="round,pad=0.04,rounding_size=0.10",
                     facecolor="#f4f7fa", edgecolor=accent, linewidth=0.9))
        ax.text(0.45, y + 0.70, head, color=accent, fontsize=7.2,
                fontweight="bold", va="center")
        ax.text(0.45, y + 0.28, bodytext, color=INK, fontsize=5.9,
                va="center", linespacing=1.3)
        if i < len(stages) - 1:
            ax.add_patch(FancyArrowPatch((5.0, y), (5.0, y - 0.30),
                         arrowstyle="-|>", mutation_scale=7, color=GREY, linewidth=0.8))
    _save(fig, "paper_fig1_pipeline.png")


# ------------------------------------------------------- static figures
def fig_cooling_curve(obs: pd.DataFrame, phases: pd.DataFrame) -> None:
    work = obs.dropna(subset=["effluent_temp_c", "phase_id"]).copy()
    work = work[work["phase_id"].isin(set(phases["phase_id"]))]
    work["elapsed_min"] = work.groupby("phase_id")["timestamp_utc"].transform(
        lambda s: (s - s.min()).dt.total_seconds() / 60.0)
    work["shift_c"] = work.groupby("phase_id")["effluent_temp_c"].transform(
        lambda s: s - s.iloc[0])
    work = work[work["elapsed_min"] <= 120]

    fig, ax = plt.subplots(figsize=(COL_IN, 2.45))
    for pid in phases.sort_values("duration_min", ascending=False)["phase_id"].head(90):
        t = work[work["phase_id"] == pid]
        if len(t) > 2:
            ax.plot(t["elapsed_min"], t["shift_c"], color=GREY, alpha=0.10, lw=0.4)

    bins = np.arange(0, 122, 4)
    work["bin"] = pd.cut(work["elapsed_min"], bins=bins, labels=bins[:-1])
    styles = {"Tank 1 discharging": (CYAN, "-"), "Tank 2 discharging": (BLUE, "--")}
    for grp, chunk in work.groupby("comparison_group", observed=True):
        prof = chunk.groupby("bin", observed=True)["shift_c"].mean()
        n = chunk.groupby("bin", observed=True)["shift_c"].size()
        prof = prof[n >= 30]
        if prof.empty:
            continue
        colour, dash = styles.get(str(grp), (AMBER, "-"))
        ax.plot(prof.index.astype(float), prof.to_numpy(), color=colour,
                ls=dash, lw=1.6, label=str(grp).replace(" discharging", ""))

    ax.axhline(0, color=INK, lw=0.6)
    ax.set_xlabel("Elapsed time within discharge phase (min)")
    ax.set_ylabel("Temperature change (°C)")
    ax.set_xlim(0, 120)
    leg = ax.legend(title="Discharging tank", frameon=True, framealpha=0.95,
                    loc="lower left", borderpad=0.4)
    leg.get_title().set_fontsize(6.5)
    _save(fig, "paper_fig2_cooling_curve.png")


def fig_rate_distribution(phases: pd.DataFrame) -> None:
    r = phases["cooling_rate_c_per_min"].dropna().to_numpy()
    lo, hi = np.percentile(r, [1, 99])
    inside = r[(r >= lo) & (r <= hi)]
    mean, median = float(r.mean()), float(np.median(r))

    fig, ax = plt.subplots(figsize=(COL_IN, 2.35))
    ax.hist(inside, bins=55, color="#9ec5d8", edgecolor="#44708a", linewidth=0.3)
    ax.axvline(mean, color=AMBER, lw=1.4, label=f"Mean {mean:+.6f}")
    ax.axvline(median, color=INK, lw=1.4, ls="--", label=f"Median {median:+.6f}")
    ax.set_xlabel(RATE_LABEL + "\npositive = effluent cooled")
    ax.set_ylabel("Discharge phases")
    ax.ticklabel_format(axis="x", style="sci", scilimits=(-3, -3), useMathText=True)
    ax.xaxis.get_offset_text().set_fontsize(6.5)
    ax.legend(frameon=True, framealpha=0.95, loc="upper right")
    _save(fig, "paper_fig3_rate_distribution.png")


def fig_rate_comparison(phases: pd.DataFrame) -> None:
    """Two groupings stacked, so each panel keeps the full column width."""
    fig, axes = plt.subplots(2, 1, figsize=(COL_IN, 3.5), sharex=True)
    panels = [
        ("comparison_group", "By discharging tank",
         {"Tank 1 discharging": "Tank 1", "Tank 2 discharging": "Tank 2"},
         [CYAN, BLUE]),
        ("season_group", "By half-year period",
         {"Cooling season (Sep-Feb)": "Sep–Feb", "Warming season (Mar-Aug)": "Mar–Aug"},
         [BLUE, AMBER]),
    ]
    for ax, (col, heading, short, colours) in zip(axes, panels):
        labels, data = [], []
        for label, chunk in phases.groupby(col, observed=True):
            s = chunk["cooling_rate_c_per_min"].dropna()
            labels.append(f"{short.get(str(label), label)}\nn = {len(s):,}")
            data.append(s.to_numpy())
        bp = ax.boxplot(data, tick_labels=labels, patch_artist=True, orientation="horizontal",
                        widths=0.55, showfliers=True,
                        flierprops=dict(marker=".", markersize=1.6,
                                        markerfacecolor=GREY,
                                        markeredgecolor="none", alpha=0.45),
                        medianprops=dict(color=INK, lw=1.2),
                        whiskerprops=dict(color=INK, lw=0.8),
                        capprops=dict(color=INK, lw=0.8))
        for patch, colour in zip(bp["boxes"], colours):
            patch.set_facecolor(colour)
            patch.set_alpha(0.35)
            patch.set_edgecolor(INK)
            patch.set_linewidth(0.8)
        ax.axvline(0, color=AMBER, lw=0.8, ls=":")
        ax.set_title(heading, loc="left", fontsize=7.5, pad=3)
        combined = np.concatenate(data)
        span = np.percentile(combined, [1.5, 98.5])
        pad = 0.3 * (span[1] - span[0])
        ax.set_xlim(span[0] - pad, span[1] + pad)
    axes[-1].set_xlabel(RATE_LABEL + "\npositive = effluent cooled")
    axes[-1].ticklabel_format(axis="x", style="sci", scilimits=(-3, -3),
                              useMathText=True)
    axes[-1].xaxis.get_offset_text().set_fontsize(6.5)
    fig.tight_layout(h_pad=1.0)
    _save(fig, "paper_fig4_rate_comparison.png")


# ------------------------------------------- animation frames (native)
# Exported through Kaleido rather than screenshotted, so the text is real
# vector-rendered type at print resolution. The layout is sized for the
# 3.5 inch column: a 14 pt label on a 430 px canvas lands at about 8 pt
# once the image is placed in the paper.
PLOT_W, PLOT_H, SCALE = 430, 250, 5

PRINT_LAYOUT = dict(
    paper_bgcolor="white",
    plot_bgcolor="white",
    font=dict(color=INK, size=13, family="DejaVu Serif, Times New Roman, serif"),
    xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=INK, ticks="outside"),
    yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=INK, ticks="outside"),
    margin=dict(l=78, r=16, t=26, b=48),
    showlegend=False,
)


def frames_animation1(obs: pd.DataFrame) -> list[str]:
    """Two frames of the chronological temperature reveal."""
    work = obs.dropna(subset=["effluent_temp_c", "timestamp_utc"])
    work = work[work["comparison_group"].notna()]
    daily = (work.set_index("timestamp_utc")["effluent_temp_c"]
             .resample("1D").mean().dropna().reset_index())
    daily.columns = ["date", "temp_c"]
    daily["month"] = daily["date"].dt.strftime("%Y-%m")
    months = sorted(daily["month"].unique())
    chosen = [months[len(months) // 2], months[-1]]

    xr = [daily["date"].min(), daily["date"].max()]
    yr = [daily["temp_c"].min() - 0.6, daily["temp_c"].max() + 0.6]

    descriptors = ["(a) mid-record", "(b) final frame"]
    out = []
    for i, (month, desc) in enumerate(zip(chosen, descriptors), start=1):
        shown = daily[daily["month"] <= month]
        fig = go.Figure(go.Scatter(x=shown["date"], y=shown["temp_c"],
                                   mode="lines", line=dict(color=CYAN, width=1.3)))
        fig.update_layout(**PRINT_LAYOUT,
                          title=dict(text=f"{desc} \u2014 frame {month}",
                                     x=0.015, y=0.98,
                                     font=dict(size=12.5, color=GREY)))
        fig.update_xaxes(range=xr, title_text="Date", nticks=7)
        fig.update_yaxes(range=yr, title_text="Effluent temp. (°C)")
        name = f"paper_anim1_frame{i}.png"
        fig.write_image(os.path.join(FIG, name), width=PLOT_W, height=PLOT_H, scale=SCALE)
        print(f"  {name:34s} {PLOT_W*SCALE}x{PLOT_H*SCALE} px   ({month})")
        out.append(name)
    return out


def frames_animation2(phases: pd.DataFrame) -> list[str]:
    """One warming-season and one cooling-season frame, same axes."""
    work = phases.dropna(subset=["cooling_rate_c_per_min"]).copy()
    work["month"] = work["start_time"].dt.strftime("%Y-%m")
    lo, hi = np.percentile(work["cooling_rate_c_per_min"], [1, 99])
    edges = np.linspace(lo, hi, 41)
    centres = (edges[:-1] + edges[1:]) / 2

    counts_by_month = {}
    for month, chunk in work.groupby("month"):
        s = chunk["cooling_rate_c_per_min"]
        s = s[(s >= lo) & (s <= hi)]
        counts_by_month[month] = np.histogram(s, bins=edges)[0]

    # Pick the fullest month in each season, so each frame is representative.
    def best(season_prefix: str) -> str:
        cand = work[work["season_group"].str.startswith(season_prefix)]
        return cand["month"].value_counts().idxmax()

    chosen = [(best("Warming"), AMBER, "(a) warming season"),
              (best("Cooling"), BLUE, "(b) cooling season")]
    tallest = max(int(c.max()) for c in counts_by_month.values())

    out = []
    for i, (month, colour, desc) in enumerate(chosen, start=1):
        chunk = work.loc[work["month"] == month, "cooling_rate_c_per_min"]
        fig = go.Figure(go.Bar(x=centres, y=counts_by_month[month],
                               marker=dict(color=colour, line=dict(width=0))))
        fig.add_vline(x=float(chunk.mean()), line=dict(color=INK, width=1.6))
        fig.update_layout(**PRINT_LAYOUT, bargap=0.04,
                          title=dict(
                              text=(f"{desc} \u2014 frame {month}, n = {len(chunk):,}, "
                                    f"mean {chunk.mean():+.6f}"),
                              x=0.015, y=0.98, font=dict(size=12.5, color=GREY)))
        fig.update_xaxes(range=[lo, hi], title_text="Cooling rate (°C/min)",
                         tickformat=".0e", nticks=5)
        fig.update_yaxes(range=[0, tallest * 1.08], title_text="Phases")
        name = f"paper_anim2_frame{i}.png"
        fig.write_image(os.path.join(FIG, name), width=PLOT_W, height=PLOT_H, scale=SCALE)
        print(f"  {name:34s} {PLOT_W*SCALE}x{PLOT_H*SCALE} px   ({month}, n={len(chunk):,})")
        out.append(name)
    return out


# ------------------------------------------------ interface screenshots
def _firefox_shot(url_or_file: str, out_name: str, width=1500, height=1120) -> str:
    out = os.path.join(FIG, out_name)
    if os.path.exists(out):
        os.remove(out)
    subprocess.run(
        ["firefox", "--headless", "--screenshot", out,
         f"--window-size={width},{height}", url_or_file],
        check=False, capture_output=True, timeout=180,
    )
    if not os.path.exists(out):
        raise RuntimeError(f"headless screenshot failed for {url_or_file}")
    with Image.open(out) as im:
        print(f"  {out_name:34s} {im.size[0]}x{im.size[1]} px")
    return out


# A still capture cannot show an entry animation, and firing the shot
# mid-animation caught the card at opacity 0. This pins every animation to
# its final frame, which is the state a reader should see.
FREEZE_CSS = (
    "<style>"
    "*,*::before,*::after{animation:none !important;transition:none !important;"
    "opacity:1 !important}"
    # The cooling curve is DRAWN by its animation (dashoffset 520 -> 0) and the
    # probe travels along it, so freezing alone would leave both hidden. Pin
    # them to the end state the animation reaches.
    ".curve .trace{stroke-dashoffset:0 !important}"
    ".curve .probe{transform:translate(236px,36px) !important}"
    "</style>")


def _render_to_file(html: str) -> str:
    """Rewrite asset URLs to local paths and write the page to a temp file."""
    html = html.replace('href="/static/', f'href="file://{ROOT}/static/')
    html = html.replace('src="/research/figure/',
                        f'src="file://{ROOT}/outputs/static/')
    html = re.sub(r"<iframe[^>]*></iframe>", "", html)
    html = html.replace("</head>", FREEZE_CSS + "</head>")
    tmp = tempfile.mkdtemp(prefix="ind03-shot-")
    page = os.path.join(tmp, "page.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(html)
    return page


def shot_signin() -> str:
    """Public page, but still rendered through the test client so the
    temporary-database guard in shot_dashboard applies to both."""
    os.environ.setdefault("SECRET_KEY", "figure-capture-only")
    scratch = tempfile.mkdtemp(prefix="ind03-figdb-")
    os.environ.setdefault("DATABASE_URL",
                          f"sqlite:///{os.path.join(scratch, 'figures.db')}")
    import app as app_module

    flask_app = app_module.create_app()
    flask_app.config.update(TESTING=True)
    html = flask_app.test_client().get("/login").get_data(as_text=True)
    return _firefox_shot(f"file://{_render_to_file(html)}",
                         "paper_ui_signin.png", 1100, 820)


def shot_dashboard() -> str:
    """The dashboard needs a session, so render it through the test client and
    screenshot that HTML. Same template, same CSS, same data - just captured at
    a resolution the browser panel cannot provide.

    The throwaway account is created in a TEMPORARY database, set before the
    app is imported. Writing it to instance/accounts.db would repopulate the
    account database that ships empty to the evaluator.
    """
    scratch = tempfile.mkdtemp(prefix="ind03-figdb-")
    os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(scratch, 'figures.db')}"
    os.environ.setdefault("SECRET_KEY", "figure-capture-only")
    import app as app_module
    from models import db

    flask_app = app_module.create_app()
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    assert "instance" not in flask_app.config["SQLALCHEMY_DATABASE_URI"], (
        "figure capture must not touch the real account database")
    with flask_app.app_context():
        db.create_all()

    client = flask_app.test_client()
    email, password = "figure@example.com", "figure-capture-only-1"
    client.post("/register", data={"full_name": "Figure Capture", "email": email,
                                   "password": password,
                                   "confirm_password": password})
    client.post("/login", data={"email": email, "password": password})
    html = client.get("/dashboard").get_data(as_text=True)

    path = _firefox_shot(f"file://{_render_to_file(html)}",
                         "paper_ui_dashboard.png", 1150, 1500)
    # Crop to the Overview and Thermal-monitoring panels. A full-page capture
    # scaled into a 3.5 inch column renders its body text far too small to
    # read; cropping trades completeness for legibility of the part that
    # actually carries the result values.
    with Image.open(path) as im:
        im.crop((0, 0, im.width, min(im.height, 1000))).save(path)
    with Image.open(path) as im:
        print(f"  {'paper_ui_dashboard.png (cropped)':34s} {im.size[0]}x{im.size[1]} px")
    return path


# --------------------------------------------------------- composition
def stack(names: list[str], out_name: str) -> None:
    """Concatenate frames vertically. Each frame already carries its own
    (a)/(b) descriptor in its title, so nothing is drawn over the images."""
    gap = 14
    ims = [Image.open(os.path.join(FIG, n)).convert("RGB") for n in names]
    w = max(i.width for i in ims)
    ims = [i if i.width == w else i.resize((w, round(i.height * w / i.width)),
                                           Image.LANCZOS) for i in ims]
    height = sum(i.height for i in ims) + gap * (len(ims) - 1)
    canvas = Image.new("RGB", (w, height), "white")
    draw = ImageDraw.Draw(canvas)
    y = 0
    for index, im in enumerate(ims):
        canvas.paste(im, (0, y))
        y += im.height
        if index < len(ims) - 1:
            draw.line([(0, y + gap // 2), (w, y + gap // 2)], fill=GRID, width=2)
            y += gap
    canvas.save(os.path.join(FIG, out_name), quality=95)
    print(f"  {out_name:34s} {canvas.size[0]}x{canvas.size[1]} px")


def main() -> None:
    for required in (PHASES, OBS):
        if not os.path.isfile(required):
            raise SystemExit(f"missing {required}; run python -m analysis.pipeline first")

    phases = pd.read_csv(PHASES, parse_dates=["start_time", "end_time"])
    obs = pd.read_csv(OBS, parse_dates=["timestamp_utc"])

    summary = json.load(open(os.path.join(ROOT, "outputs", "tables",
                                          "cleaning_summary.json")))
    steps = {st["description"][:28]: st for st in summary["steps"]}
    counts = {
        "original": summary["original_row_count"],
        "after_period": summary["original_row_count"] - summary["rows_removed_period_filter"],
        "after_tank": summary["steps"][2]["rows_out"],
        "after_temp": summary["steps"][3]["rows_out"],
        "retained": summary["rows_retained"],
        "phases": summary["phases_identified"],
        "analysed": summary["phases_analysed"],
    }

    print("static graphs (drawn at final print size):")
    fig_pipeline(counts)
    fig_cooling_curve(obs, phases)
    fig_rate_distribution(phases)
    fig_rate_comparison(phases)

    print("animation frames (native Kaleido export, not screenshots):")
    a1 = frames_animation1(obs)
    a2 = frames_animation2(phases)

    print("interface screenshots (headless, high resolution):")
    shots = [os.path.basename(shot_signin()), os.path.basename(shot_dashboard())]

    print("composites:")
    stack(a1, "paper_fig5_anim1.jpg")
    stack(a2, "paper_fig6_anim2.jpg")
    stack(shots, "paper_fig7_interface.jpg")

    dims = {}
    for name in sorted(os.listdir(FIG)):
        path = os.path.join(FIG, name)
        try:
            with Image.open(path) as im:
                dims[name] = [im.width, im.height]
        except Exception:
            pass
    with open(os.path.join(FIG, "_dims.json"), "w") as fh:
        json.dump(dims, fh, indent=1)
    print(f"\nwrote {len(dims)} figures and refreshed _dims.json")


if __name__ == "__main__":
    main()
