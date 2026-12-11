"""Command line entry point.

Reads every file in the input directory and reports what was loaded.
"""

from __future__ import annotations

import argparse
import sys

from network_diff_check.exceptions import NetworkDiffCheckError
from network_diff_check.input_loader import DEFAULT_INPUT_DIR, load_inputs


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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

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


if __name__ == "__main__":
    raise SystemExit(main())
