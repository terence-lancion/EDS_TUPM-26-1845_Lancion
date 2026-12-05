#!/usr/bin/env bash
# Build the three LMS submission items.
#
#   ./scripts/make_submission.sh <StudentNumber> <Surname>
#
# Produces, in dist/:
#   EDS_<StudentNumber>_<Surname>.zip        complete application source + outputs
#   <Surname>_<StudentNumber>_IEEE_Paper.pdf the final paper
#
# Excluded from the ZIP, deliberately: the virtual environment, the .env secret
# file, the private account database, the 246 MB source dataset (the README
# carries exact acquisition instructions), node_modules, and caches.

set -euo pipefail

if [ $# -ne 2 ]; then
  echo "usage: $0 <StudentNumber> <Surname>" >&2
  echo "example: $0 123456 Dela Cruz" >&2
  exit 2
fi

STUDENT_NUMBER="$1"
SURNAME="$2"
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

NAME="EDS_${STUDENT_NUMBER}_${SURNAME}"
DIST="${PROJECT_ROOT}/dist"
STAGE="${DIST}/${NAME}"
PAPER_SRC="research/paper/IEEE_Paper_IND03_Effluent_Cooling_Rates.pdf"
PAPER_OUT="${SURNAME}_${STUDENT_NUMBER}_IEEE_Paper.pdf"

# --- Preconditions -----------------------------------------------------
missing=0
for required in \
  "$PAPER_SRC" \
  "outputs/static/cooling_curve.png" \
  "outputs/static/rate_distribution.png" \
  "outputs/static/rate_comparison.png" \
  "outputs/animations/temperature_progression.html" \
  "outputs/animations/rate_evolution.html" \
  "outputs/tables/analysis_results.json" \
  "data/processed/discharge_phases.csv" \
  "README.md" "requirements.txt"
do
  if [ ! -f "$required" ]; then
    echo "MISSING: $required" >&2
    missing=1
  fi
done
if [ "$missing" -ne 0 ]; then
  echo >&2
  echo "Run 'python -m analysis.pipeline' (and rebuild the paper) first." >&2
  exit 1
fi

# --- Stage -------------------------------------------------------------
rm -rf "$STAGE"
mkdir -p "$STAGE"

rsync -a \
  --exclude '.venv/' --exclude 'venv/' --exclude 'env/' \
  --exclude '.env' --exclude 'instance/' \
  --exclude '*.db' --exclude '*.sqlite' --exclude '*.sqlite3' \
  --exclude 'data/original/*.csv' --exclude 'data/original/*.log' \
  --exclude 'data/processed/cleaned_observations.csv' \
  --exclude 'node_modules/' \
  --exclude '__pycache__/' --exclude '*.pyc' --exclude '.pytest_cache/' \
  --exclude '.git/' --exclude 'dist/' \
  --exclude 'page-*.jpg' \
  ./ "$STAGE/"

# Keep the expected folder, with a note instead of the 246 MB file.
mkdir -p "$STAGE/data/original"
cat > "$STAGE/data/original/HOW_TO_OBTAIN_THE_DATASET.txt" <<'TXT'
The approved dataset is not bundled here: at 246 MB it exceeds common
repository and upload limits. It is openly licensed (CC BY) and downloads
without an account.

  Title : Time Series Dataset for Modeling and Forecasting of N2O in
          Wastewater Treatment (Version 4)
  By    : L. D. Hansen, A. Rani, D. Ortiz Arroyo, P. Durdevic
  Where : https://data.mendeley.com/datasets/xmbxhscgpr/1
  DOI   : 10.17632/xmbxhscgpr.4
  File  : aved_raw.csv  (245,765,293 bytes)

Download it into THIS directory, then run:

  python -m analysis.pipeline

The filtered subset actually analysed (data/processed/discharge_phases.csv)
IS included in this submission, and may be redistributed under CC BY with
attribution to the authors above.
TXT

# --- Package -----------------------------------------------------------
( cd "$DIST" && rm -f "${NAME}.zip" && zip -qrX "${NAME}.zip" "$NAME" )
rm -rf "$STAGE"
cp "$PAPER_SRC" "${DIST}/${PAPER_OUT}"

# --- Report ------------------------------------------------------------
echo "Submission items written to dist/:"
echo
printf '  %-44s %s\n' "${NAME}.zip" "$(du -h "${DIST}/${NAME}.zip" | cut -f1)"
printf '  %-44s %s\n' "$PAPER_OUT" "$(du -h "${DIST}/${PAPER_OUT}" | cut -f1)"
echo
echo "The third LMS item is the public GitHub repository URL."
echo
echo "Verifying nothing private was packaged..."
if unzip -l "${DIST}/${NAME}.zip" | grep -Eq '\.env$|accounts\.db|aved_raw\.csv|node_modules/|\.venv/'; then
  echo "  FAILED: the archive contains a file that must not be submitted." >&2
  unzip -l "${DIST}/${NAME}.zip" | grep -E '\.env$|accounts\.db|aved_raw\.csv|node_modules/|\.venv/' >&2
  exit 1
fi
echo "  OK - no secrets, no account database, no virtual environment, no raw dataset."
echo "  $(unzip -l "${DIST}/${NAME}.zip" | tail -1 | awk '{print $2}') files packaged."
