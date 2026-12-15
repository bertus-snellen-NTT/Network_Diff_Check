"""Network_Diff_Check: compare CLI output of network devices around a change."""

from network_diff_check.exceptions import (
    InputNotFoundError,
    NetworkDiffCheckError,
)
from network_diff_check.comparer import ComparisonResult, compare
from network_diff_check.detect import detect_input_type
from network_diff_check.input_loader import (
    DEFAULT_INPUT_DIR,
    discover_input_files,
    load_inputs,
    read_input_file,
    resolve_input_file,
)
from network_diff_check.parsers import parse_entries

__all__ = [
    "DEFAULT_INPUT_DIR",
    "ComparisonResult",
    "InputNotFoundError",
    "NetworkDiffCheckError",
    "compare",
    "detect_input_type",
    "discover_input_files",
    "load_inputs",
    "parse_entries",
    "read_input_file",
    "resolve_input_file",
]
