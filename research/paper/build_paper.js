/* Builds the IEEE two-column research paper as a .docx.
   Run:  node build_paper.js
   Every numerical value below is taken from outputs/tables/analysis_results.json
   produced by `python -m analysis.pipeline`. */
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell,
  WidthType, AlignmentType, SectionType, HeadingLevel, BorderStyle, ShadingType,
} = require("docx");

const ROOT = path.resolve(__dirname, "..", "..");
const FIG = path.join(ROOT, "research", "figures");
const DIMS = JSON.parse(fs.readFileSync(path.join(FIG, "_dims.json"), "utf8"));

/* Measured values are READ from the pipeline's own export rather than typed
   in. Processing times change on every run, and a hardcoded figure here goes
   stale the moment the pipeline is re-run -- which the consistency test then
   (correctly) fails on. */
const RESULTS = JSON.parse(fs.readFileSync(
  path.join(ROOT, "outputs", "tables", "analysis_results.json"), "utf8"));
const T = RESULTS.timings;
const t2 = (key) => T[key].toFixed(2);

const FONT = "Times New Roman";
const BODY = 20;      // half-points => 10 pt
const SMALL = 18;     // 9 pt
const COL_PT = 252;   // 3.5 inch single column, in points

/* ------------------------------------------------------------- helpers */
const run = (text, o = {}) =>
  new TextRun({ text, font: FONT, size: o.size || BODY, bold: !!o.bold, italics: !!o.italics,
                smallCaps: !!o.smallCaps, superScript: !!o.sup,
                subScript: !!o.sub });

const body = (text, o = {}) =>
  new Paragraph({
    alignment: o.align || AlignmentType.JUSTIFIED,
    spacing: { after: o.after === undefined ? 0 : o.after, line: 240 },
    indent: o.noIndent ? undefined : { firstLine: 288 },  // 0.2"
    children: Array.isArray(text) ? text : [run(text, o)],
  });

const sectionHead = (text) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 200, after: 100 },
    children: [run(text, { smallCaps: true })],
  });

const subHead = (text) =>
  new Paragraph({
    spacing: { before: 140, after: 60 },
    children: [run(text, { italics: true })],
  });

const eq = (children) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 100, after: 100 },
    children: children,
  });

const caption = (text) =>
  new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { before: 80, after: 180 },
    children: [run(text, { size: 16 })],
  });

function figure(file, capText, widthPt = COL_PT) {
  const d = DIMS[file];
  if (!d) throw new Error("missing dimensions for " + file);
  const h = Math.round((widthPt * d[1]) / d[0]);
  const ext = file.toLowerCase().endsWith(".png") ? "png" : "jpg";
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 160, after: 0 },
      children: [new ImageRun({
        type: ext,
        data: fs.readFileSync(path.join(FIG, file)),
        transformation: { width: widthPt, height: h },
      })],
    }),
    caption(capText),
  ];
}

function table(rows, opts = {}) {
  const nCols = rows[0].length;
  const total = opts.width || COL_PT * 20;   // DXA: 1pt = 20 DXA
  const colW = Array(nCols).fill(Math.floor(total / nCols));
  const sz = opts.size || 15;
  return new Table({
    columnWidths: colW,
    width: { size: total, type: WidthType.DXA },
    rows: rows.map((cells, r) =>
      new TableRow({
        tableHeader: r === 0,
        children: cells.map((c, i) =>
          new TableCell({
            width: { size: colW[i], type: WidthType.DXA },
            shading: r === 0 ? { type: ShadingType.CLEAR, fill: "E6E6E6" } : undefined,
            margins: { top: 20, bottom: 20, left: 60, right: 60 },
            children: [new Paragraph({
              alignment: i === 0 ? AlignmentType.LEFT : AlignmentType.RIGHT,
              spacing: { after: 0, line: 220 },
              children: [run(String(c), { size: sz, bold: r === 0 })],
            })],
          })),
      })),
  });
}

const tableCaption = (text) =>
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 160, after: 60 },
    children: [run(text, { size: 16, smallCaps: true })],
  });

const gap = (after = 120) => new Paragraph({ spacing: { after }, children: [run("")] });

/* ------------------------------------------------------- title section */
const titleChildren = [
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 160 },
    children: [run("Statistical Analysis and Visualization of Industrial Effluent Cooling Rates Under Varying Operating and Seasonal Conditions", { size: 48 })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 40 },
    children: [run("Terence Raine Lancion", { size: 24 })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 20 },
    children: [run("1", { size: 14, sup: true }),
               run("Department of Electronics Engineering, Technological University of the Philippines, Manila", { size: 20 })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 40 },
    children: [run("terenceraine.lancion@tup.edu.ph", { size: 20 })],
  }),
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 240 },
    children: [run("Student Number: TUPM-26-1845  ·  Computer Programming 1, A.Y. 2026–2027  ·  Topic ID: IND-03", { size: 18 })],
  }),
];

/* -------------------------------------------------------- body section */
const C = [];

// ---- Abstract
C.push(new Paragraph({
  alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 100, line: 240 },
  children: [
    run("Abstract—", { bold: true, italics: true, size: SMALL }),
    run("Industrial effluent carries heat as well as pollutant load, and the rate at which that heat is lost affects biological treatment kinetics and the thermal load placed on receiving waters. A cooling rate, however, is a derived quantity that is only meaningful when both temperatures describe the same process stream and the elapsed time between them was measured rather than assumed. This paper reports a reproducible analysis of effluent cooling rates in a full-scale municipal wastewater treatment plant serving approximately 350,000 population equivalent, using two years of openly licensed SCADA measurements comprising 906,815 records. A unique filter restricts the analysis to one biological line on which two tank temperature sensors report simultaneously and on which the plant states which tank is discharging, retaining 197,863 records. Because consecutive two-minute readings are frequently identical where the signal has not refreshed, the unit of observation is the discharge phase rather than the raw sampling interval; 7,420 complete phases were analysed. The mean cooling rate is −0.000047 °C/min with a median of 0.000000 °C/min, a sample standard deviation of 0.001128 °C/min and a skewness of +3.400. The two discharging tanks differ by +0.000013 °C/min, a negligible amount, whereas the two documented half-year periods differ by −0.000178 °C/min. Correlations between cooling rate and inflow are statistically detectable but practically negligible (Spearman ρ = −0.082). The analysis is delivered as a Flask web application with authenticated access, three static graphs and two playable animations, in which every reported statistic is regenerated by a single pipeline run completing in approximately 7.1 s.", { size: SMALL }),
  ],
}));
C.push(new Paragraph({
  alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 160, line: 240 },
  children: [
    run("Keywords—", { bold: true, italics: true, size: SMALL }),
    run("effluent cooling rate; wastewater treatment; thermal behaviour; SCADA time series; descriptive statistics; data visualization; Flask web application", { size: SMALL }),
  ],
}));

// ---- I. Introduction
C.push(sectionHead("I.  Introduction"));
C.push(body("Wastewater arriving at a treatment plant carries thermal energy, and the temperature of the water leaving the biological stage is an operational variable in its own right. Temperature governs the kinetics of the microbial processes on which secondary treatment depends, it sets the saturation concentration of dissolved oxygen, and on discharge it contributes to the thermal load imposed on the receiving water body. Understanding how effluent temperature evolves is therefore relevant both to process control inside the plant and to the environmental assessment of what leaves it.", { noIndent: true }));
C.push(body("A cooling rate is not a measurement. It is a quantity derived from two temperatures and an elapsed time, and it only carries meaning when three conditions hold: both temperatures describe the same process stream, the interval between them was genuinely measured, and the interval is long enough that the change exceeds the resolution and update behaviour of the instrument that produced it. Much of the published work that touches on wastewater temperature reports the temperature itself rather than its rate of change, and datasets that pair a labelled effluent temperature with a documented elapsed interval on an identified stream are scarce."));
C.push(body("This work addresses that gap for one full-scale plant. The research problem is to determine, from measured data alone, what cooling rates characterise the effluent of a biological treatment line, how variable those rates are, and whether they differ between documented operating conditions."));
C.push(subHead("A.  Research objectives"));
C.push(body("The objectives are: to identify an authentic, openly licensed dataset that genuinely supports a cooling-rate calculation; to implement a reproducible processing and statistical pipeline over it; to quantify the cooling rates and their variability; to compare documented operating groups; and to deliver the analysis through an authenticated web application in which every figure and statistic derives from a single reproducible run.", { noIndent: true }));
C.push(subHead("B.  Research questions"));
C.push(body("RQ1. How does effluent temperature change across an observed discharge interval? RQ2. What cooling rates are typical, and how variable are they? RQ3. Do cooling rates differ between the two discharging tanks of one line, or between documented half-year periods? RQ4. Is there a measurable association between cooling rate, effluent temperature and plant inflow? RQ5. What can, and cannot, be concluded from the observed thermal behaviour?", { noIndent: true }));
C.push(subHead("C.  Scope and limitations"));
C.push(body("The study covers one biological line of one plant over two years. The temperature sensors are installed in the biological tanks rather than in a discharge pipe, so the analysis describes the temperature of the stream at the tank that is discharging. No claim is made about treatment efficiency, regulatory compliance or environmental safety, and no causal relationship is asserted. The limitations are set out in full in Section VI.", { noIndent: true }));

// ---- II. Literature review
C.push(sectionHead("II.  Literature Review"));
C.push(body("The dependence of biological treatment on temperature is long established. Charley, Hooper and McLee [1] measured nitrification kinetics in activated sludge across a range of temperatures and dissolved oxygen concentrations and reported a substantially higher apparent activation energy below 20 °C than above it, which implies that a given temperature change matters more in cold conditions than in warm ones. This motivates treating the cold and warm halves of the year as distinct operating regimes rather than pooling them, as is done in Section IV.", { noIndent: true }));
C.push(body("Gnida et al. [2] examined an industrial wastewater nitrification system and found efficiency falling sharply below roughly 16 °C, describing the sludge as highly sensitive to temperature change. Johnston, LaPara and Behrens [3] followed a full-scale plant through a seasonal nitrification failure and observed performance declining as wastewater temperature fell, while finding that no single nitrifying group correlated significantly with the temperature change. Together these establish that effluent temperature is an operationally consequential variable at full scale, and also that its effects are mediated by mechanisms a temperature series alone cannot resolve — a caution this study adopts when interpreting its own correlations."));
C.push(body("Two studies address wastewater temperature as a resource rather than a constraint. Cipolla and Maglionico [4] analysed the variability of flow rate and temperature in the Bologna sewer network for heat-recovery purposes, demonstrating that useful thermal structure exists in municipal wastewater and that it varies systematically with season and time of day. Muschalla et al. [5] extended this by modelling in-sewer heat recovery subject to treatment-specific temperature limits, making explicit the trade-off between extracting heat upstream and preserving the temperature the biological stage requires. Both make the magnitude of wastewater temperature change an engineering quantity worth measuring, which is the premise of the present work."));
C.push(body("At the discharge end, Biedunkova et al. [6] review the effects of thermal discharges on aquatic ecosystems and the chemical processes they drive, establishing why the temperature of water leaving a facility is an environmental variable and not merely a process one. Their review also makes clear that an effect on a receiving water depends on discharge volume, mixing and the receiving body's own regime — none of which are available in the present dataset, which is why no environmental conclusion is drawn here."));
C.push(body("On the methodological side, Khurshid and Pani [7] review data-driven process monitoring of biological wastewater treatment plants and note recurring obstacles in plant data: missing values, sensor faults and inconsistent sampling. Their account matches the behaviour encountered in this dataset and informed the explicit quality-flag and plausibility rules described in Section IV. Collectively, the literature establishes temperature as consequential, establishes that plant data is imperfect in characteristic ways, and leaves open the specific question this paper addresses: what the rate of effluent temperature change actually is, measured on an identified stream over documented intervals."));

// ---- III. Architecture
C.push(sectionHead("III.  System Architecture and Mathematical Framework"));
C.push(subHead("A.  Application architecture"));
C.push(body("The system extends a Flask web application developed in Laboratory Activity 10. Retained from that foundation are the app.py / models.py / forms.py structure, a SQLite-backed user model with hashed passwords, Flask-WTF validated forms with CSRF protection, Flask-Login session handling, a shared base template with navigation, and the protected-page pattern. The original Activity 10 source could not be recovered from the development machine; the foundation was therefore reconstructed to the specified architecture rather than carried forward from the original files, and this is disclosed here and in the project documentation.", { noIndent: true }));
C.push(body("Added for this work are an independent analysis package, a protected research dashboard, a dataset explorer, a methodology view, animated authentication pages, protected routes for research output files, an action that re-runs the pipeline on demand, and typed exception handling that renders readable messages instead of stack traces."));
C.push(body("The analysis package imports nothing from Flask. No statistic is computed in a route handler, so the entire pipeline runs from the command line and the reported numbers are reproducible without the web application. Research outputs — figures, animations and exported tables — are served through authenticated routes rather than from the public static directory, so a signed-out request for any of them is redirected to the sign-in page."));
C.push(subHead("B.  Cooling-rate equation"));
C.push(body("One cooling rate is computed per discharge phase:", { noIndent: true }));
C.push(new Paragraph({
  alignment: AlignmentType.CENTER, spacing: { before: 100, after: 100 },
  children: [run("r = ( T", { italics: true }), run("initial", { sup: true, size: 16 }),
             run(" − T", { italics: true }), run("final", { sup: true, size: 16 }),
             run(" ) / Δt      [°C·min", { italics: true }), run("−1", { sup: true, size: 16 }), run("]", { italics: true })],
}));
C.push(body("where T_initial and T_final are the first and last measured effluent temperatures of the phase and Δt is the measured elapsed time between them. A positive r denotes cooling; a negative r denotes warming. The matched-location difference between the receiving and discharging tanks is reported separately in °C as a temperature change and is never divided by a time, because the hydraulic retention time between the two tanks is not documented in the dataset.", { noIndent: true }));
C.push(subHead("C.  Mathematical definitions and evaluation strategy"));
C.push(body("All variances and standard deviations are sample statistics computed with NumPy [8] using ddof = 1; the discharge phases observed in the filtered subset are treated as a sample of plant operation rather than as its complete population. The sample variance is", { noIndent: true }));
C.push(eq([run("s", { italics: true }), run("2", { sup: true, size: 16 }),
           run(" = ( 1 / ( n − 1 ) ) Σ ( x"), run("i", { sub: true, size: 16 }),
           run(" − x̄ )"), run("2", { sup: true, size: 16 })]));
C.push(body("so that variance carries squared units while the standard deviation s carries the variable's own units. Where fewer than two observations are available the statistic is reported as unavailable rather than as zero.", { noIndent: true }));
C.push(body("Skewness is the adjusted Fisher–Pearson standardised third moment, computed from NumPy moments:", { noIndent: true }));
C.push(eq([run("g"), run("1", { sub: true, size: 16 }),
           run(" = m"), run("3", { sub: true, size: 16 }),
           run(" / m"), run("2", { sub: true, size: 16 }),
           run("3/2", { sup: true, size: 16 }),
           run("  ,   m"), run("k", { sub: true, size: 16 }),
           run(" = ( 1 / n ) Σ ( x"), run("i", { sub: true, size: 16 }),
           run(" − x̄ )"), run("k", { sup: true, size: 16 })]));
C.push(body("This is the definition SciPy [9] returns with bias = True, and the implementation is verified against SciPy in the project's test suite. A positive g₁ denotes a longer right tail.", { noIndent: true }));
C.push(body("Outliers are identified by Tukey's rule [14], with an observation flagged when it falls outside the fence", { noIndent: true }));
C.push(eq([run("[ Q"), run("1", { sub: true, size: 16 }),
           run(" − 1.5 · IQR ,  Q"), run("3", { sub: true, size: 16 }),
           run(" + 1.5 · IQR ]  ,   IQR = Q"), run("3", { sub: true, size: 16 }),
           run(" − Q"), run("1", { sub: true, size: 16 })]));
C.push(body("Flagged observations are counted and retained, never deleted. Quartiles use linear interpolation.", { noIndent: true }));
C.push(body("Association is measured with both the Pearson coefficient,", { noIndent: true }));
C.push(eq([run("r = Σ ( x"), run("i", { sub: true, size: 16 }), run(" − x̄ )( y"),
           run("i", { sub: true, size: 16 }), run(" − ȳ ) / √[ Σ ( x"),
           run("i", { sub: true, size: 16 }), run(" − x̄ )"), run("2", { sup: true, size: 16 }),
           run(" Σ ( y"), run("i", { sub: true, size: 16 }), run(" − ȳ )"),
           run("2", { sup: true, size: 16 }), run(" ]")]));
C.push(body("and the Spearman coefficient ρ, which is the same expression evaluated on the ranks of x and y with ties averaged. The coefficient read as primary is selected from the observed distribution shape rather than fixed in advance: a strongly skewed variable is reported with Spearman. No coefficient is reported for a constant variable, since its denominator is zero.", { noIndent: true }));
C.push(body("The implementation uses Python with NumPy [8], SciPy [9] for verification, pandas [10] for file handling and data preparation, Matplotlib [11] for the static graphs and Plotly for the animations."));

// ---- IV. Pipeline
C.push(sectionHead("IV.  Data Processing Pipeline"));
C.push(subHead("A.  Dataset provenance and licence"));
C.push(body("The data are drawn from the openly published dataset of Hansen et al. [12], hosted on Mendeley Data under a CC BY licence and documented in an accompanying preprint [13]. The records are SCADA measurements from a full-scale Danish municipal wastewater treatment plant serving approximately 350,000 population equivalent. The file contains 906,815 records and 49 columns spanning 2022-06-11 to 2024-06-11. Records lie on a one-minute grid while each individual signal reports approximately every two minutes, so blank cells in the wide table are expected rather than indicative of data loss. Every signal is stored as a value column paired with a quality flag column.", { noIndent: true }));
C.push(body("Eleven of the 49 columns are used: the timestamp; the Tank 1 and Tank 2 temperatures of biological line 3 in °C; the signals stating which tank receives the inflow and which tank the treated wastewater leaves from; the plant inflow rate; and the corresponding quality flags. The licence permits redistribution with attribution. The source file is 246 MB and therefore exceeds common repository file limits, so the project distributes the filtered subset together with exact acquisition instructions."));
C.push(subHead("B.  Unique filter"));
C.push(body("The filter exists to guarantee that every cooling rate describes one identified effluent stream over an interval that was really measured. Its conditions are: biological line 3 only, being the only line instrumented for temperature; both tank temperature sensors reporting in the same record, so the two locations form a matched pair; an operating period beginning at the first record where both sensors report, which excludes the start of the file where they are empty throughout; a discharging tank reported as 1 or 2, since records reporting tank 0 identify no stream; temperature readings carrying the accepted quality flag; temperatures within 0–45 °C; a phase lasting at least 10 minutes and containing at least 5 readings; and no gap longer than 6 minutes within a phase.", { noIndent: true }));
C.push(body("The treatment of the quality flag is derived from the data rather than assumed. Readings carrying flag 1 occupy a single confined period, exhibit a markedly narrower spread than flag-0 readings, and every negative inflow value in the entire file carries flag 1. That is the behaviour of a reject flag, and flag 0 is therefore taken as the accepted value."));
C.push(tableCaption("Table I.  Row trail through the pipeline"));
C.push(table([
  ["Stage", "Removed", "Remaining"],
  ["Original file", "—", "906,815"],
  ["Operating-period condition", "24,545", "882,270"],
  ["Discharging tank stated", "374,267", "508,003"],
  ["Both temperatures present", "295,042", "212,961"],
  ["Quality-flag rule", "15,098", "197,863"],
  ["Implausible temperature", "0", "197,863"],
  ["Duplicate timestamps", "0", "197,863"],
  ["Discharge phases identified", "—", "8,759"],
  ["Phases too short or sparse", "1,339", "7,420"],
]));
C.push(caption("A further 2,184 inflow readings were blanked as invalid; the rows were retained because their temperature measurements remain valid observations."));
C.push(subHead("C.  Unit of observation"));
C.push(body("The raw two-minute interval is unsuitable as the unit of observation. Inspection of consecutive readings shows that 40.6 % of raw two-minute differences are exactly zero, because the signal has frequently not refreshed between successive rows. A rate computed from two such readings measures the acquisition cadence rather than the process. The discharge phase — a run of consecutive records during which the same tank discharges without a break — is the longest interval over which the dataset guarantees a single identified effluent stream, and is therefore adopted instead. The analysed phases have a mean duration of 52.0 minutes, a median of 42.0 minutes and a range of 10 to 306 minutes.", { noIndent: true }));
C.push(subHead("D.  Comparison groups"));
C.push(body("Two groupings are used, both documented operating conditions of the same line. The first is the discharging tank: 3,705 phases with Tank 1 discharging and 3,715 with Tank 2. The second is the documented half-year period: 3,527 phases in the cooling season (September–February) and 3,893 in the warming season (March–August).", { noIndent: true }));
C.push(...figure("paper_fig1_pipeline.png", "Fig. 1.  The eight-stage processing pipeline, with the record counts produced by the run reported in this paper. Stages 3 and 4 are the unique filter and the cleaning rules; stage 5 produces the cooling rates."));

// ---- V. Results
C.push(sectionHead("V.  Results"));
C.push(subHead("A.  Descriptive statistics"));
C.push(body("Table II reports the descriptive statistics for the two principal numerical variables and for the phase duration. All values are sample statistics with ddof = 1.", { noIndent: true }));
C.push(tableCaption("Table II.  Descriptive statistics (n = 7,420 phases)"));
C.push(table([
  ["Statistic", "Cooling rate (°C/min)", "Effluent temp. (°C)"],
  ["Count", "7,420", "7,420"],
  ["Mean", "−0.000047", "15.1088"],
  ["Median", "0.000000", "15.1992"],
  ["Minimum", "−0.039786", "8.623"],
  ["Maximum", "+0.046115", "21.124"],
  ["Range", "0.085901", "12.501"],
  ["Std. deviation", "0.001128", "2.4344"],
  ["Variance", "1.273 × 10⁻⁶", "5.9264"],
  ["Skewness (g₁)", "+3.400", "+0.120"],
  ["IQR", "0.001017", "3.752"],
]));
C.push(body("The mean cooling rate lies below the median and the skewness is strongly positive at +3.400, indicating a distribution with a long right tail in which a small number of phases pull the mean away from the typical value. For this variable the median is the better summary of central tendency. The effluent temperature itself is close to symmetric (g₁ = +0.120) across a 12.5 °C annual range."));
C.push(body("Of the 7,420 analysed phases, 3,387 cooled, 3,598 warmed and 435 showed no measurable change. The matched-location difference between the receiving and discharging tanks has a mean of +0.001344 °C and a median of 0.000000 °C, so the two tanks of the line sit at essentially the same temperature at any moment."));
C.push(...figure("paper_fig2_cooling_curve.png", "Fig. 2.  Effluent cooling curve: change in temperature against elapsed time within a discharge phase. Faint traces are individual phases; the two heavy lines are the mean profile for each discharging tank. Temperatures are expressed as a change from each phase's own starting value, because the absolute level is dominated by season."));
C.push(...figure("paper_fig3_rate_distribution.png", "Fig. 3.  Distribution of the per-phase cooling rates, with mean and median reference lines. The horizontal axis is clipped to the 1st–99th percentile for readability; the number of phases falling outside that window is stated in the figure."));
C.push(subHead("B.  Outlier assessment"));
C.push(body("Applying Tukey's rule to the cooling rate gives Q1 = −0.000565, Q3 = +0.000452 and IQR = 0.001017 °C/min, producing fences at −0.002091 and +0.001978 °C/min. 158 of the 7,420 phases fall outside those bounds, or 2.13 %. All 158 are retained in the analysis. Applying the same rule to the phase-mean effluent temperature flags no observations at all, with fences at 7.496 °C and 22.504 °C against an observed range of 8.623–21.124 °C.", { noIndent: true }));
C.push(body("A flagged rate is a statistically unusual value, not an established fault. At a treatment plant an unusually rapid temperature change may equally reflect a storm inflow, a change in process phase, or a sensor artefact, and this dataset does not contain the information required to distinguish between them."));
C.push(subHead("C.  Correlation"));
C.push(tableCaption("Table III.  Correlation of cooling rate with other variables"));
C.push(table([
  ["Variable pair", "n", "Pearson r", "Spearman ρ"],
  ["Rate vs. effluent temp.", "7,420", "+0.0560", "+0.0863"],
  ["Rate vs. inflow", "6,850", "+0.0664", "−0.0820"],
  ["Rate vs. phase duration", "7,420", "+0.0776", "+0.0745"],
], { size: 14 }));
C.push(body("Spearman is read as primary for every pair. The cooling-rate distribution is strongly non-normal (g₁ = +3.400), and a rank-based coefficient describes a monotonic association more honestly than Pearson, which heavy tails distort. The disagreement in sign between the two coefficients for rate against inflow is itself diagnostic: it indicates that the relationship is not linear and that the Pearson value is being driven by extreme observations."));
C.push(body("All three associations are weak. With n of the order of 7,000, coefficients of this magnitude are statistically detectable while explaining under one per cent of the variance, so significance here reflects sample size rather than effect size. None of these correlations supports a causal interpretation."));
C.push(subHead("D.  Group comparison"));
C.push(tableCaption("Table IV.  Cooling rate by comparison group (°C/min)"));
C.push(table([
  ["Group", "n", "Mean", "Median", "SD"],
  ["Tank 1 discharging", "3,705", "−0.000040", "0.000000", "0.001166"],
  ["Tank 2 discharging", "3,715", "−0.000054", "0.000000", "0.001090"],
  ["Cooling season (Sep–Feb)", "3,527", "−0.000141", "−0.000131", "0.001243"],
  ["Warming season (Mar–Aug)", "3,893", "+0.000038", "+0.000164", "0.001006"],
], { size: 13 }));
C.push(body("The two discharging tanks differ by +0.000013 °C/min in the mean, against group standard deviations of approximately 0.0011 °C/min. The difference is roughly one per cent of the within-group spread and is not a material difference. The two half-year periods differ by −0.000178 °C/min, an order of magnitude larger than the between-tank difference and comparable to a sixth of the within-group standard deviation. The medians separate in the same direction and more clearly: −0.000131 against +0.000164 °C/min."));
C.push(...figure("paper_fig4_rate_comparison.png", "Fig. 4.  Cooling rate by comparison group. Top: by discharging tank. Bottom: by documented half-year period. Outliers are drawn because they are retained in the analysis. The axis is trimmed to the 1.5th–98.5th percentile so the boxes remain legible; the dotted line marks zero. The two tank distributions sit on top of one another, while the two half-year distributions are visibly displaced to either side of zero."));
C.push(subHead("E.  Animations and application interface"));
C.push(body("Both animations are generated by the pipeline from the same analysed frames and play inside the protected dashboard with Play and Pause controls and a month slider. Representative frames appear in Figs. 5 and 6, and the application interface in Fig. 7.", { noIndent: true }));
C.push(...figure("paper_fig5_anim1.jpg", "Fig. 5.  Representative frames from Animation 1, the chronological reveal of the daily mean effluent temperature. The frame variable is the calendar month. Two annual cycles are visible, from a summer maximum near 20.7 °C to a January minimum near 9.0 °C. Straight segments bridge documented gaps in the record."));
C.push(...figure("paper_fig6_anim2.jpg", "Fig. 6.  Representative frames from Animation 2, the per-month distribution of the cooling rate. Each frame shows that month's own distribution rather than an accumulation. The two months shown are the fullest month of each season and happen to contain the same number of phases (n = 825), so the shapes are directly comparable. The warming-season frame is displaced towards positive rates and the cooling-season frame towards negative rates, which is the seasonal contrast reported in Table IV. Both frames share the axes used throughout the animation."));
C.push(...figure("paper_fig7_interface.jpg", "Fig. 7.  The application. (a) The animated Sign In page, which uses an animated cooling curve, thermal gradients and a flowing-liquid motif; the curve is shown in its completed state, since a still cannot convey the drawing animation. (b) The protected research dashboard, cropped to the overview and thermal-monitoring panels. Both are reproduced to show layout and information hierarchy rather than to be read; the values they display are reported in Tables I–IV."));

// ---- VI. Discussion
C.push(sectionHead("VI.  Technical Discussion"));
C.push(subHead("A.  Engineering interpretation"));
C.push(body("The central quantitative finding is that effluent cooling rates in this plant are very small. A mean of −0.000047 °C/min corresponds to −0.0028 °C per hour, and even the 99th-percentile magnitudes remain below 0.002 °C/min. This is consistent with the physical situation: the biological tanks of a plant serving 350,000 population equivalent hold a large thermal mass, and over the 42-minute median duration of a discharge phase that mass cannot change temperature appreciably. The effluent temperature is effectively stationary on the timescale of a single phase, while varying by 12.5 °C over the annual cycle visible in Fig. 5.", { noIndent: true }));
C.push(body("The near-equal split between phases that cooled (3,387) and phases that warmed (3,598) reinforces this. At the phase timescale the dominant signal is not a systematic loss of heat but small fluctuations about an essentially constant level, with the balance tipping slightly towards warming overall."));
C.push(subHead("B.  Group differences"));
C.push(body("That the two discharging tanks do not differ is the expected result and a useful negative one: two vessels on the same line, sharing an influent and an aeration system, should be thermally alike, and the data confirm that at a resolution of about one per cent of the within-group spread. Had a difference appeared, it would have pointed to an instrumentation problem rather than to a process one.", { noIndent: true }));
C.push(body("The seasonal difference is the substantive result, and its direction merits attention because it is opposite to naive expectation. In the September–February period the mean and median rates are negative, meaning the discharging tank tends to warm slightly within each phase; in March–August they are positive, meaning it tends to cool slightly. The long-run seasonal trend runs the other way, with temperatures falling through autumn and rising through spring. The two are not in conflict: they describe different timescales. A plausible mechanism is the contrast between influent and tank temperature. In winter the arriving wastewater is considerably colder than the tank contents, and a tank that has just ceased receiving that influent and is discharging will tend to recover towards its own equilibrium, registering as within-phase warming. In summer the contrast is smaller and the sign reverses. This explanation is consistent with the observed pattern but is not established by it; the dataset contains no influent temperature measurement with which to test it, and that test would be the natural next step."));
C.push(subHead("C.  Limitations of the data"));
C.push(body("Several limitations constrain what these results can support. The sensors are installed in the biological tanks and not in a discharge pipe, so the analysis describes the temperature of the stream at the tank that is discharging rather than a pipe-outlet measurement. The hydraulic retention time between the two tanks is undocumented, which is why the matched-location difference is reported in °C and never converted to a rate.", { noIndent: true }));
C.push(body("The record is not continuous. The daily series retained after filtering contains 317 days spread across the two-year window, interrupted by 27 gaps longer than one day, the longest exceeding 50 days. Two isolated days in August 2023, sitting inside one of those outages, carry a daily mean near 6.5 °C against surrounding summer values of 19–20 °C; these produced no analysable phase under the phase-length rules and are therefore excluded from both the statistics and the figures. No calibration metadata accompanies the dataset, and the companion documentation states a sensor uncertainty of ±5 % within ±3 °C of the calibration point while noting the absence of calibration records. Finally, the thermal variation observed here is driven by season, weather and influent conditions rather than by any engineered cooling device, so the rates characterise observed behaviour and not the performance of a cooling system."));
C.push(subHead("D.  Statistical limitations"));
C.push(body("The cooling-rate distribution is heavily concentrated near zero and strongly right-tailed, so summary statistics that assume approximate normality are inappropriate; medians and rank-based coefficients are reported alongside means for that reason. The group comparisons are descriptive. No significance test is claimed, because with samples of several thousand almost any difference attains significance while the engineering question is whether a difference is large enough to matter — which Table IV answers directly by placing each difference against the within-group spread.", { noIndent: true }));
C.push(subHead("E.  Application performance"));
C.push(body(`The complete pipeline runs in approximately ${T.total_s.toFixed(1)} s on a consumer laptop, measured end to end from reading the 246 MB source file to writing the exported tables. The measurement scope covers loading and standardisation (${t2("load_and_standardize_s")} s), filtering and cleaning (${t2("filter_and_clean_s")} s), the cooling-rate calculation (${t2("cooling_rates_s")} s), the statistics (${t2("statistics_s")} s) and the generation of all five visualizations (${t2("visualizations_s")} s). Figure generation therefore dominates, and the statistical work itself is a negligible fraction of the total. The project's automated test suite comprises 39 tests covering authentication, route protection, the statistical functions against independently computed values, each expected error path, and a consistency check that reads the numbers back out of this paper and compares them against the pipeline's exported results.`, { noIndent: true }));

// ---- VII. Conclusion
C.push(sectionHead("VII.  Conclusion"));
C.push(body("This study quantified effluent cooling rates in a full-scale wastewater treatment plant from two years of openly licensed SCADA measurements, analysing 7,420 discharge phases drawn from 906,815 original records. The cooling rates are small, with a mean of −0.000047 °C/min, a median of 0.000000 °C/min and a sample standard deviation of 0.001128 °C/min, and the distribution is strongly right-tailed (g₁ = +3.400). The two discharging tanks of the line are thermally indistinguishable, differing by +0.000013 °C/min, while the two documented half-year periods differ by −0.000178 °C/min with medians separating in the same direction. Associations with effluent temperature, inflow and phase duration are statistically detectable but practically negligible.", { noIndent: true }));
C.push(body("All five research objectives were met. An authentic CC BY dataset genuinely supporting the calculation was identified and verified at column level; a reproducible pipeline was implemented and tested; the rates and their variability were quantified; two documented groupings were compared; and the analysis is delivered through an authenticated web application in which every figure and statistic is regenerated by a single run."));
C.push(body("The principal limitations are that the sensors measure tank contents rather than a discharge pipe, that the record is interrupted by substantial gaps, that no calibration metadata exists, and that the study covers one line of one plant. Three improvements follow directly. First, pairing the analysis with an influent temperature series would allow the proposed mechanism for the seasonal reversal to be tested rather than merely proposed. Second, applying the same pipeline to a second plant would establish whether the magnitudes reported here are typical. Third, a plant with instrumentation on the discharge pipe itself would remove the main interpretive caveat of this work."));

// ---- References
C.push(sectionHead("References"));
const refs = [
  "R. A. Charley, D. G. Hooper, and A. G. McLee, “Nitrification kinetics in activated sludge at various temperatures and dissolved oxygen concentrations,” Water Research, vol. 14, no. 10, pp. 1387–1396, 1980, doi: 10.1016/0043-1354(80)90002-0.",
  "A. Gnida, J. Wiszniowski, E. Felis, J. Sikora, J. Surmacz-Górska, and K. Miksch, “The effect of temperature on the efficiency of industrial wastewater nitrification and its (geno)toxicity,” Archives of Environmental Protection, vol. 42, no. 1, pp. 27–34, 2016, doi: 10.1515/aep-2016-0003.",
  "J. Johnston, T. LaPara, and S. Behrens, “Composition and dynamics of the activated sludge microbiome during seasonal nitrification failure,” Scientific Reports, vol. 9, no. 1, 2019, doi: 10.1038/s41598-019-40872-4.",
  "S. S. Cipolla and M. Maglionico, “Heat recovery from urban wastewater: analysis of the variability of flow rate and temperature in the sewer of Bologna, Italy,” Energy Procedia, vol. 45, pp. 288–297, 2014, doi: 10.1016/j.egypro.2014.01.031.",
  "D. Muschalla, W. Sprung, S. Reinstaller, M. Pichler, and F. Kretschmer, “Model-based assessment of in-sewer heat recovery potentials considering wastewater treatment-specific temperature limits,” Water Science & Technology, vol. 90, no. 2, pp. 432–445, 2024, doi: 10.2166/wst.2024.190.",
  "O. Biedunkova, P. Kuznietsov, O. Pinchuk, and Y. Trach, “Thermal discharges from nuclear power plants: a review of their effects on aquatic ecosystems and environmental chemical processes,” Water, Air, & Soil Pollution, vol. 237, no. 11, 2026, doi: 10.1007/s11270-026-09357-9.",
  "A. Khurshid and A. K. Pani, “Machine learning approaches for data-driven process monitoring of biological wastewater treatment plant: a review of research works on benchmark simulation model,” Environmental Monitoring and Assessment, vol. 195, no. 8, 2023, doi: 10.1007/s10661-023-11463-8.",
  "C. R. Harris et al., “Array programming with NumPy,” Nature, vol. 585, no. 7825, pp. 357–362, 2020, doi: 10.1038/s41586-020-2649-2.",
  "P. Virtanen et al., “SciPy 1.0: fundamental algorithms for scientific computing in Python,” Nature Methods, vol. 17, no. 3, pp. 261–272, 2020, doi: 10.1038/s41592-019-0686-2.",
  "W. McKinney, “Data structures for statistical computing in Python,” in Proc. 9th Python in Science Conf., 2010, pp. 56–61, doi: 10.25080/Majora-92bf1922-00a.",
  "J. D. Hunter, “Matplotlib: a 2D graphics environment,” Computing in Science & Engineering, vol. 9, no. 3, pp. 90–95, 2007, doi: 10.1109/MCSE.2007.55.",
  "L. D. Hansen, A. Rani, D. Ortiz Arroyo, and P. Durdevic, “Time series dataset for modeling and forecasting of N2O in wastewater treatment,” version 4, Mendeley Data, 2024, doi: 10.17632/xmbxhscgpr.4. [Dataset, CC BY].",
  "L. D. Hansen, A. Rani, D. Ortiz Arroyo, and P. Durdevic, “Time series dataset for modeling and forecasting of N2O in wastewater treatment,” arXiv:2407.05959, 2024.",
  "J. W. Tukey, Exploratory Data Analysis. Reading, MA, USA: Addison-Wesley, 1977.",
];
refs.forEach((t, i) => {
  C.push(new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 40, line: 220 },
    indent: { left: 400, hanging: 400 },
    children: [run(`[${i + 1}]  ${t}`, { size: SMALL })],
  }));
});

/* ----------------------------------------------------------- document */
const doc = new Document({
  styles: { default: { document: { run: { font: FONT, size: BODY } } } },
  sections: [
    {
      properties: {
        page: { size: { width: 12240, height: 15840 },
                margin: { top: 1080, bottom: 1440, left: 900, right: 900 } },
      },
      children: titleChildren,
    },
    {
      properties: {
        type: SectionType.CONTINUOUS,
        page: { size: { width: 12240, height: 15840 },
                margin: { top: 1080, bottom: 1440, left: 900, right: 900 } },
        column: { count: 2, space: 360, equalWidth: true },
      },
      children: C,
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  const out = path.join(__dirname, "IEEE_Paper_IND03_Effluent_Cooling_Rates.docx");
  fs.writeFileSync(out, buf);
  console.log("wrote " + out + " (" + buf.length + " bytes)");
});
