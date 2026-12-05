"""
Exception types for the analysis pipeline.

Each one carries a message intended to be shown to a user as-is, so that a
failure in the pipeline produces readable feedback in the Flask views instead
of an exception page or an unexplained zero.
"""

from __future__ import annotations


class DatasetError(Exception):
    """Base class for every expected, reportable pipeline failure."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail

    def __str__(self) -> str:
        if self.detail:
            return f"{self.message} ({self.detail})"
        return self.message


class DatasetFileNotFoundError(DatasetError):
    """The approved dataset file is not present on disk."""


class MissingColumnError(DatasetError):
    """One or more required columns are absent from the dataset."""

    def __init__(self, missing: list[str], available: list[str] | None = None) -> None:
        self.missing = list(missing)
        detail = None
        if available is not None:
            detail = f"{len(available)} columns found in file"
        super().__init__(
            "The dataset is missing required column(s): " + ", ".join(self.missing),
            detail=detail,
        )


class ConversionError(DatasetError):
    """A numeric or date field could not be converted at all."""


class EmptySubsetError(DatasetError):
    """The unique filter retained no rows."""


class InsufficientDataError(DatasetError):
    """Too few valid observations remain for the requested statistic."""

    def __init__(self, what: str, have: int, need: int) -> None:
        self.have = have
        self.need = need
        super().__init__(
            f"Not enough valid observations to compute {what}: "
            f"{have} available, {need} required."
        )
