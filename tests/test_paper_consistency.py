"""Consistency check: the paper must quote the application's own numbers.

Every value listed here is read from the pipeline's exported results and then
searched for in the text of the research paper. If a pipeline run changes a
result and the paper is not updated, this test fails -- which is the only
reliable guard against the dashboard and the paper drifting apart.
"""

import html
import json
import os
import re
import zipfile

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS = os.path.join(ROOT, "outputs", "tables", "analysis_results.json")
DOCX = os.path.join(
    ROOT, "research", "paper", "IEEE_Paper_IND03_Effluent_Cooling_Rates.docx"
)


def _paper_text() -> str:
    """Read the paper's text straight out of the .docx.

    The file is a ZIP of XML, so no external converter is needed and the test
    runs anywhere the project runs.
    """
    if not os.path.isfile(DOCX):
        pytest.skip("the paper has not been built yet; run research/paper/build_paper.js")

    with zipfile.ZipFile(DOCX) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")

    # Paragraph and tab boundaries become spaces so words do not run together.
    xml = re.sub(r"</w:p>|<w:br[^>]*/>|<w:tab[^>]*/>", " ", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    text = html.unescape(text)
    # Normalise the typographic characters a word processor introduces.
    for bad, good in (("\u2212", "-"), ("\u2009", " "), ("\u00a0", " "),
                      ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(bad, good)
    return re.sub(r"\s+", " ", text)


def _results() -> dict:
    if not os.path.isfile(RESULTS):
        pytest.skip("no pipeline results on disk; run python -m analysis.pipeline")
    with open(RESULTS, encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture(scope="module")
def paper():
    return _paper_text()


@pytest.fixture(scope="module")
def results():
    return _results()


def _present(text: str, value: str) -> bool:
    return value in re.sub(r"\s+", " ", text)


def test_row_counts_match(paper, results):
    cs = results["cleaning_summary"]
    for key in ("original_row_count", "rows_retained", "phases_identified",
                "phases_analysed"):
        formatted = f"{cs[key]:,}"
        assert _present(paper, formatted), f"{key} ({formatted}) missing from the paper"


def test_headline_cooling_rate_statistics_match(paper, results):
    rate = results["descriptive_statistics"][0]
    expected = {
        "mean": f"{rate['mean']:+.6f}".replace("+", ""),
        "sd": f"{rate['standard_deviation']:.6f}",
        "skew": f"{rate['skewness']:+.3f}".replace("+", ""),
        "iqr": f"{rate['iqr']:.6f}",
    }
    for name, value in expected.items():
        assert _present(paper, value), f"cooling-rate {name} ({value}) missing"


def test_effluent_temperature_statistics_match(paper, results):
    temp = results["descriptive_statistics"][1]
    assert _present(paper, f"{temp['mean']:.4f}")
    assert _present(paper, f"{temp['standard_deviation']:.4f}")


def test_outlier_bounds_and_count_match(paper, results):
    out = results["outlier_assessment"][0]
    assert _present(paper, f"{out['q1']:.6f}".lstrip("-"))
    assert _present(paper, f"{out['q3']:.6f}".lstrip("+"))
    assert _present(paper, f"{out['iqr']:.6f}")
    assert _present(paper, str(out["flagged_total"]))
    assert _present(paper, f"{out['flagged_percent']:.2f}")


def test_group_sizes_and_means_match(paper, results):
    for comparison in results["group_comparisons"]:
        for group in comparison["groups"]:
            assert _present(paper, f"{group['count']:,}"), group["group"]
            assert _present(paper, f"{group['mean']:.6f}".lstrip("-")), group["group"]


def test_group_mean_differences_match(paper, results):
    tank, season = results["group_comparisons"]
    assert _present(paper, f"{abs(tank['mean_difference']):.6f}")
    assert _present(paper, f"{abs(season['mean_difference']):.6f}")


def test_correlation_coefficients_match(paper, results):
    for corr in results["correlations"]:
        assert _present(paper, f"{abs(corr['pearson_r']):.4f}"), corr["y"]
        assert _present(paper, f"{abs(corr['spearman_rho']):.4f}"), corr["y"]


def test_phase_counts_by_outcome_match(paper, results):
    thermal = results["thermal_monitoring"]
    for key in ("phases_that_cooled", "phases_that_warmed", "phases_unchanged"):
        assert _present(paper, f"{thermal[key]:,}"), key


def test_reported_processing_time_matches_a_real_measurement(paper, results):
    """The paper quotes a measured runtime, not an estimate."""
    timings = results["timings"]
    for key in ("load_and_standardize_s", "filter_and_clean_s", "visualizations_s"):
        assert _present(paper, f"{timings[key]:.2f}"), key


def test_dataset_identifiers_match(paper, results):
    assert _present(paper, "10.17632/xmbxhscgpr.4")
    assert _present(paper, f"{results['dataset']['original_row_count']:,}")
