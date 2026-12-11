"""Exceptions for Network_Diff_Check."""


class NetworkDiffCheckError(Exception):
    """Base exception for the project."""


class InputNotFoundError(NetworkDiffCheckError):
    """Raised when the input directory or an input file cannot be found."""
