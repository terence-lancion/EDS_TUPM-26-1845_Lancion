"""
Research analysis package for IND-03: Effluent Cooling Rates.

This package is deliberately independent of Flask.  Nothing here imports the
app, touches a request, or knows about authentication — the whole pipeline can
be run from the command line, which is what makes the reported numbers
reproducible and testable.

Pipeline order (see README):
    load_dataset -> validate_dataset -> standardize_data -> apply_unique_filter
    -> clean_dataset -> calculate_cooling_rates -> statistics -> visualizations
    -> export_analysis_results
"""

from analysis.errors import (
    DatasetError,
    EmptySubsetError,
    InsufficientDataError,
    MissingColumnError,
)

__all__ = [
    "DatasetError",
    "MissingColumnError",
    "EmptySubsetError",
    "InsufficientDataError",
]
