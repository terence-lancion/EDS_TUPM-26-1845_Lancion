# Statistical Analysis and Visualization of Industrial Effluent Cooling Rates

**Topic ID:** IND-03 — Effluent Cooling Rates
**Author:** Terence Raine Lancion · Student Number TUPM-26-1845
**Course:** Computer Programming 1 — Final Project
**Institution:** Technological University of the Philippines – Manila, College of Engineering, Electronics Engineering Department
**Academic year:** 2026–2027
**Instructor:** Engr. Gilfred Allen M. Madrigal

---

## 1 · Research overview

Wastewater leaving a biological treatment line carries heat as well as load, and the rate at which that effluent gains or loses temperature affects biological reaction rates, dissolved oxygen capacity and the thermal load placed on the receiving water. A cooling **rate**, however, is a derived quantity: it is only meaningful when both temperatures come from the same process stream and the elapsed time between them was actually measured.

This application takes two years of SCADA measurements from a full-scale treatment plant, uses the plant's own phase signal to identify which tank was discharging at each moment, and computes one cooling rate for every complete discharge phase.

**Research questions**

1. How does effluent temperature change across an observed discharge phase?
2. What cooling rates are typical, and how variable are they?
3. Do cooling rates differ between the two discharging tanks, or between the two half-year periods?
4. Is there a measurable association between cooling rate, effluent temperature and plant inflow?
5. What can, and cannot, be concluded from the observed thermal behaviour?

---

## 2 · Dataset source and licence

Hansen, L. D., Rani, A., Ortiz Arroyo, D., \& Durdevic, P. (2024). *Time Series Dataset for Modeling and Forecasting of N2O in Wastewater Treatment* (Version 4) \[Data set\]. Mendeley Data. [https://doi.org/10.17632/xmbxhscgpr.4](https://doi.org/10.17632/xmbxhscgpr.4)

| Field | Value |
| --- | --- |
| Provider | Mendeley Data (Aalborg Universitet, Denmark) |
| Licence | **CC BY** — share, copy and modify with attribution |
| Redistribution | Permitted with attribution |
| Plant | Full-scale WWTP, ≈350,000 population equivalent |
| File | `aved_raw.csv`, 245,765,293 bytes, 49 columns |
| Records | 906,815 rows, 2022-06-11 → 2024-06-11 |
| Cadence | one row per minute; each signal reports every \~2 minutes |
| Companion paper | arXiv:2407.05959 (CC BY 4.0) |

### Columns used (11 of 49)

| Source column | Analysis name | Unit |
| --- | --- | --- |
| `time` | `timestamp_utc` / `timestamp_local` | ISO 8601, mixed UTC offsets |
| `BIOLOGY.LINE 3 TANK 1.TEMPERATURE value` | `temp_tank1_c` | degrees Celsius |
| `BIOLOGY.LINE 3 TANK 2.TEMPERATURE value` | `temp_tank2_c` | degrees Celsius |
| `BIOLOGY.LINE 3.PROCESSPHASE.OUTLET TANK value` | `outlet_tank` | 1 or 2 (which tank discharges) |
| `BIOLOGY.LINE 3.PROCESSPHASE.INLET TANK value` | `inlet_tank` | 1 or 2 (which tank receives inflow) |
| `INLET.Q value` | `inlet_flow` | plant inflow rate, as reported |
| the matching `… quality` column for each of the above | `*_quality` | flag, 0 accepted |

---

## 3 · Unique filtering strategy

The filter guarantees that every cooling rate describes **one identified effluent stream over an interval that was really measured**. It is implemented in Python in `analysis/cooling_rates.py`, and the dashboard reads its description from the same constants that execute it, so the documented filter cannot drift from the executed one.

1. Biological line 3 only — the only line in this dataset carrying temperature sensors.
2. Both tank temperature sensors must report in the same record, so the two locations form a matched pair.
3. The operating period starts at the first record where both sensors report, which excludes the start of the file where they are empty throughout.
4. The discharging tank must be reported as 1 or 2; records reporting tank 0 identify no stream.
5. Temperature readings must carry quality flag 0.
6. Temperatures must lie between 0 and 45 °C to be physically plausible.
7. A discharge phase must last ≥ 10 minutes and contain ≥ 5 readings.
8. A gap longer than 6 minutes ends a phase, so no rate spans a break in the record.

**Why flag 0 is treated as "accepted"** — this is read from the data, not assumed. Readings flagged 1 occupy one confined period, have a far narrower spread than flagged-0 readings, and every negative inflow value in the whole file carries flag 1. That is the behaviour of a reject flag.

### Row trail (from the current run)

| Stage | Rows |
| --- | --- |
| Original file | 906,815 |
| After the operating-period condition | 882,270 |
| After requiring a stated discharging tank | 508,003 |
| After requiring both temperatures | 212,961 |
| After the quality-flag rule | **197,863 retained** |
| Discharge phases identified | 8,759 |
| Phases too short or too sparse | 1,339 |
| **Phases analysed** | **7,420** |

---

## 4 · Mathematical methodology

**Cooling rate** — one per discharge phase:

```
r = (T_initial − T_final) / Δt        [degrees C per minute]
```

`T_initial` and `T_final` are the first and last measured effluent temperatures of that phase and `Δt` is the measured elapsed time between them. **Positive r means the effluent cooled.**

**Why the phase, and not the raw 2-minute interval, is the unit of observation:** consecutive 2-minute readings in this dataset are frequently identical because the signal has not refreshed — 40.6 % of raw 2-minute differences are exactly zero. A rate taken from two such readings measures the sensor's update cadence, not the process.

**Matched-location change** — `temp_drop_c = T(inlet tank) − T(outlet tank)`, reported in degrees Celsius as a *change* and **never divided by a time**, because the hydraulic retention time between the two tanks is not documented in this dataset.

**Statistical conventions**

| Quantity | Convention |
| --- | --- |
| Variance, standard deviation | **Sample** statistics, NumPy `ddof=1` throughout. Variance carries squared units; standard deviation carries the variable's own units. Undefined for n \< 2, reported as "not available" rather than 0. |
| Skewness | Adjusted Fisher-Pearson standardised third moment `g1 = m3 / m2**1.5`, computed from NumPy moments (equals `scipy.stats.skew` with `bias=True`). Verified against scipy in the test suite. |
| IQR | `numpy.percentile` with linear interpolation; Q1 = 25th, Q3 = 75th. |
| Outliers | Tukey's rule, 1.5 × IQR fence. Flagged observations are **counted and kept**. |
| Correlation | Pearson and Spearman both computed; the primary coefficient is chosen from the observed skewness and stated in the results. No coefficient is reported for a constant variable. |

---

## 5 · Project architecture

```
.
├── app.py                 Flask entry point: routes, auth, protected file serving
├── models.py              SQLAlchemy User model, password hashing
├── forms.py               Flask-WTF validated forms, CSRF
├── config.py              configuration; reads SECRET_KEY from the environment
├── requirements.txt       tested dependency versions
├── .env.example           template for the secret key
│
├── analysis/              the pipeline — imports nothing from Flask
│   ├── errors.py            typed, user-readable pipeline exceptions
│   ├── data_loader.py       load_dataset, validate_dataset, standardize_data
│   ├── cooling_rates.py     apply_unique_filter, clean_dataset,
│   │                        identify_discharge_phases, calculate_cooling_rates
│   ├── statistics.py        calculate_descriptive_statistics, detect_outliers,
│   │                        calculate_correlations, compare_groups, skewness
│   ├── visualizations.py    generate_static_visualizations,
│   │                        generate_animated_visualizations
│   └── pipeline.py          run_pipeline, export_analysis_results
│
├── data/original/         the source file (not committed)
├── data/processed/        cleaned observations and discharge phases
├── outputs/static/        the three PNG graphs
├── outputs/animations/    the two self-contained HTML animations
├── outputs/tables/        exported numerical results and cleaning summary
├── templates/             Jinja2 templates incl. the animated auth pages
├── static/css/            the Industrial Thermal Analytics theme
├── tests/                 28 pytest tests
└── research/              IEEE paper, references and figures
```

**Retained from Laboratory Activity 10:** the `app.py` / `models.py` / `forms.py` structure, the SQLite-backed `User` model with hashed passwords, Flask-WTF validated forms with CSRF, Flask-Login session handling, the shared `base.html` layout with navigation, and the protected-page pattern.

**Added for the final project:** the `analysis/` package, the research dashboard, the dataset explorer, the methodology page, the animated Sign In / Sign Up / Sign Out pages, protected routes for research output files, the Run Analysis action, and typed error handling.

---

## 6 · Installation

Requires Python 3.12 or newer.

```
git clone <repository-url>
cd EDS_TUPM-26-1845_Lancion 
```

### Virtual environment

```
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Secret key

The application refuses to start in production without one, and prints a warning in development.

```
cp .env.example .env
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))" >> .env
```

Edit `.env` and remove the placeholder line. `.env` is excluded by `.gitignore` and must never be committed.

### Dataset

```
mkdir -p data/original
curl -L -o data/original/aved_raw.csv \
  "https://data.mendeley.com/public-files/datasets/xmbxhscgpr/files/6b064aee-f2f2-47f7-8078-4fae838a2a88/file_downloaded"
```

No account or API key is needed. Expect 246 MB. If the link changes, open [https://data.mendeley.com/datasets/xmbxhscgpr/1](https://data.mendeley.com/datasets/xmbxhscgpr/1), select version 4 and download `aved_raw.csv` into `data/original/`.

### Database

The SQLite account database is created automatically on first start, empty. No seeded accounts exist; the evaluator registers their own. To reset it, delete `instance/accounts.db` and restart.

---

## 7 · Running the application

```
python app.py
```

Then open [http://127.0.0.1:5000](http://127.0.0.1:5000).

1. **Sign up** at `/register` — the email is validated, the password must be at least 8 characters and be confirmed, and a duplicate email is rejected.
2. **Sign in** at `/login` — a successful sign-in opens the protected dashboard.
3. **Run analysis** on the dashboard — runs the whole pipeline and regenerates every figure, animation and exported table. It takes about 8 seconds.
4. **Dataset explorer** at `/dataset` — the original dataset summary, the unique filter, the cleaning trail, the comparison groups, a filterable paginated preview, and download links.
5. **Analysis \& methodology** at `/methodology` — the pipeline, the equations and the limitations.
6. **Sign out** — a POST carrying a CSRF token, followed by an animated confirmation page with a link back to Sign In.

Signing out re-protects every research page: entering a protected URL directly sends you to Sign In.

### Running the pipeline without the web application

```
python -m analysis.pipeline
```

The analysis package imports nothing from Flask, so every reported number can be reproduced from the command line.

### Regenerating visualizations

They are regenerated by any pipeline run, whether from the dashboard button or the command line. Outputs land in `outputs/static/` (PNG), `outputs/animations/` (HTML) and `outputs/tables/`.

### Playing the animations

Both play inside the protected dashboard, embedded with their own Play and Pause buttons and a month slider. The exported `outputs/animations/*.html` files are self-contained and also open directly in any browser.

### Exporting results

Every run writes `data/processed/discharge_phases.csv` (the analysis unit, committed) and `data/processed/cleaned_observations.csv` (39 MB, regenerated rather than committed), plus `outputs/tables/analysis_results.json`, `descriptive_statistics.csv`, `group_comparison.csv` and `cleaning_summary.json`. The dataset explorer offers them as authenticated downloads.

---

## 8 · Tests

```
python -m pytest tests/ -q
```

28 tests covering registration, duplicate rejection, password hashing, login success and failure, CSRF-protected POST logout, redirect of all eight protected routes when signed out, the descriptive statistics against independently computed NumPy values, skewness against scipy, the outlier rule, correlation refusal on a constant variable, the cooling-rate calculation against a synthetic series with a known trend, phase splitting across a gap, the quality-flag and negative-inflow rules, and each expected error (missing file, missing column, empty subset, insufficient data).

---

## 9 · Building the submission

```
./scripts/make_submission.sh <StudentNumber> <Surname>
```

Writes two of the three LMS items into `dist/`:

| Item | File |
| --- | --- |
| Application source, outputs and instructions | `EDS_<StudentNumber>_<Surname>.zip` |
| Final research paper | `<Surname>_<StudentNumber>_IEEE_Paper.pdf` |
|  |  |

The third item is the public GitHub repository URL.

The script refuses to run if any required output is missing, so run `python -m analysis.pipeline` first. It excludes the virtual environment, the `.env` secret, the account database, the 246 MB source dataset, `node_modules` and caches, then **verifies the finished archive** and fails if any of those slipped in. In place of the raw dataset it writes `data/original/HOW_TO_OBTAIN_THE_DATASET.txt` with the DOI and the exact download command; the filtered subset that was actually analysed is included and is redistributable under CC BY.

The archive was test-extracted into a clean directory: the application imports, and a run without the dataset present reports *"The approved dataset file was not found (expected at data/original/aved\_raw.csv; see the README for how to download it)"* rather than raising a stack trace.

---

## 10 · Principal results (current run)

| Result | Value |
| --- | --- |
| Discharge phases analysed | 7,420 |
| Mean cooling rate | −0.000047 °C/min |
| Median cooling rate | 0.000000 °C/min |
| Standard deviation | 0.001128 °C/min (sample, ddof = 1) |
| Skewness | +3.400 |
| Range | −0.03979 to +0.04612 °C/min |
| Effluent temperature | 8.59 – 21.16 °C, mean 15.11 °C |
| IQR outliers flagged | 158 of 7,420 (2.13 %), all retained |
| Tank 1 vs Tank 2 (mean difference) | +0.000013 °C/min — no material difference |
| Cooling vs warming season (mean difference) | −0.000178 °C/min |
| Correlation, rate vs inflow | Spearman ρ = −0.082 (primary), Pearson r = +0.066 |
| Pipeline processing time | ≈ 7.6 s end to end |

Phases that cooled: 3,387. Phases that warmed: 3,598. Unchanged: 435.

---

## 11 · Known limitations

- **The sensors are in the biological tanks, not in a discharge pipe.** The analysis describes the temperature of the stream at the tank that is discharging, identified from the plant's own outlet-tank signal. It is not a pipe-outlet measurement.
- **No retention time is documented**, so the matched-location temperature difference is reported in °C and never converted to a rate.
- **Raw 2-minute differences are heavily zero-inflated** because the signal does not always refresh. This is why the discharge phase is the unit of observation; it is a property of the data acquisition, not of the process.
- **Thermal variation is dominated by season, weather and influent conditions**, not by an engineered cooling device. The observed rates do not establish treatment efficiency, regulatory compliance or environmental safety.
- **No calibration metadata accompanies the dataset.** The companion paper states a sensor uncertainty of ±5 % within ±3 °C of the calibration point and notes the absence of calibration records.
- **The correlations are statistically detectable but practically negligible** (\|ρ\| \< 0.09 on n ≈ 7,000). Significance here reflects sample size, not effect size. Association is not causation.
- **A flagged outlier is not a fault.** This dataset does not contain the information needed to separate a storm inflow, a process phase change and a sensor artefact.
- **One line, one plant, two years.** Nothing here generalises to other plants or treatment configurations.
