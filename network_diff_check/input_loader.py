"""Load CLI output files from the input directory."""

from __future__ import annotations

from pathlib import Path

from network_diff_check.exceptions import InputNotFoundError

DEFAULT_INPUT_DIR = "input"

TEXT_SUFFIXES = {".txt", ".log", ".out", ".cfg", ".conf", ".raw"}


def discover_input_files(input_dir: str | Path = DEFAULT_INPUT_DIR) -> list[Path]:
    """Return the files found in the input directory, sorted by name."""
    directory = Path(input_dir)
    if not directory.is_dir():
        raise InputNotFoundError(
            f"Input directory not found: {directory.resolve()}"
        )

    files = [
        path
        for path in sorted(directory.iterdir())
        if path.is_file() and (path.suffix.lower() in TEXT_SUFFIXES or path.suffix == "")
    ]
    return files


def resolve_input_file(name: str, input_dir: str | Path = DEFAULT_INPUT_DIR) -> Path:
    """Resolve a file name to a path, relative to the input directory if needed."""
    path = Path(name)
    if path.is_file():
        return path
    candidate = Path(input_dir) / name
    if candidate.is_file():
        return candidate
    raise InputNotFoundError(
        f"Input file not found: {name} (looked in {Path(input_dir).resolve()})"
    )


def read_input_file(path: str | Path) -> str:
    """Read a single input file and return its text content."""
    file_path = Path(path)
    try:
        return file_path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise InputNotFoundError(f"Cannot read input file {file_path}: {error}") from error


def load_inputs(input_dir: str | Path = DEFAULT_INPUT_DIR) -> dict[str, str]:
    """Load every input file and return a mapping of name -> content."""
    return {
        path.name: read_input_file(path)
        for path in discover_input_files(input_dir)
    }
