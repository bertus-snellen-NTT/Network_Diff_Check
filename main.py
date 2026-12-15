"""Command line entry point.

Reads every file in the input directory, reports what was loaded and compares
the files of each detected input type, so a plain run needs no arguments.
"""

from __future__ import annotations

import argparse
import sys

from network_diff_check.comparer import compare
from network_diff_check.detect import detect_input_type
from network_diff_check.exceptions import NetworkDiffCheckError
from network_diff_check.input_loader import (
    DEFAULT_INPUT_DIR,
    load_inputs,
    read_input_file,
    resolve_input_file,
)

_CAPTURE_KEYWORDS = (("before", 0), ("during", 1), ("after", 2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="network_diff_check",
        description=(
            "Load every network device CLI output file from the input directory "
            "and compare the files of each detected input type."
        ),
    )
    parser.add_argument(
        "--input-dir",
        default=DEFAULT_INPUT_DIR,
        help=f"Directory containing the CLI output files (default: {DEFAULT_INPUT_DIR})",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        help="Print the content of each loaded input file",
    )
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("BEFORE", "AFTER"),
        help=(
            "Compare two input files and report typed differences "
            "(e.g. changed routes, learned MACs, interface status)"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.compare:
        return _run_compare(args)

    try:
        inputs = load_inputs(args.input_dir)
    except NetworkDiffCheckError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if not inputs:
        print(f"No input files found in {args.input_dir}")
        return 1

    print(f"Loaded {len(inputs)} input file(s) from {args.input_dir}:")
    for name, content in inputs.items():
        line_count = len(content.splitlines())
        print(f"  - {name} ({line_count} lines)")
        if args.print:
            print(content)

    plans = plan_comparisons(inputs)
    if not plans:
        print("Nothing to compare: no input type was captured more than once.")
        return 0

    for input_type, before_name, after_name in plans:
        print()
        print(f"Comparing {before_name} -> {after_name}")
        result = compare(inputs[before_name], inputs[after_name], input_type=input_type)
        print(result.render())

    return 0


def plan_comparisons(inputs: dict[str, str]) -> list[tuple[str, str, str]]:
    """Group the loaded files by detected input type and pair them in capture order.

    Returns a list of (input_type, before_name, after_name) comparisons. Within a
    type, files named before/during/after (in that order) are compared as
    consecutive pairs; other files follow alphabetically in the middle.
    """
    groups: dict[str, list[str]] = {}
    for name, content in inputs.items():
        groups.setdefault(detect_input_type(content, name), []).append(name)

    plans: list[tuple[str, str, str]] = []
    for input_type, names in sorted(groups.items()):
        names.sort(key=_capture_rank)
        for before_name, after_name in zip(names, names[1:]):
            plans.append((input_type, before_name, after_name))
    return plans


def _capture_rank(name: str) -> tuple[int, str]:
    lowered = name.lower()
    for keyword, rank in _CAPTURE_KEYWORDS:
        if keyword in lowered:
            return (rank, name)
    return (1, name)


def _run_compare(args: argparse.Namespace) -> int:
    try:
        before_path = resolve_input_file(args.compare[0], args.input_dir)
        after_path = resolve_input_file(args.compare[1], args.input_dir)
        before = read_input_file(before_path)
        after = read_input_file(after_path)
    except NetworkDiffCheckError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    result = compare(before, after, filename_hint=f"{before_path.name} {after_path.name}")
    print(f"Comparing {before_path.name} -> {after_path.name}")
    print(result.render())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
