"""Command line entry point.

Reads every file in the input directory and reports what was loaded.
"""

from __future__ import annotations

import argparse
import sys

from network_diff_check.comparer import compare
from network_diff_check.exceptions import NetworkDiffCheckError
from network_diff_check.input_loader import (
    DEFAULT_INPUT_DIR,
    load_inputs,
    read_input_file,
    resolve_input_file,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="network_diff_check",
        description="Load network device CLI output from the input directory.",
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

    return 0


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
