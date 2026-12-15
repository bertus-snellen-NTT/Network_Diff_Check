"""Compare two CLI output files, taking the input type into account."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from network_diff_check.detect import GENERIC_TYPE, detect_input_type
from network_diff_check.parsers import normalize_value, parse_entries

_BEFORE_HEADER = "Before"
_AFTER_HEADER = "After"
_MAX_COLUMN_WIDTH = 100


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


@dataclass
class ComparisonResult:
    """Structured result of a comparison between two CLI outputs."""

    input_type: str
    added: list[tuple[str, str]] = field(default_factory=list)
    removed: list[tuple[str, str]] = field(default_factory=list)
    changed: list[tuple[str, str, str]] = field(default_factory=list)
    generic_diff: str | None = None

    @property
    def has_differences(self) -> bool:
        return bool(self.added or self.removed or self.changed or self.generic_diff)

    def render(self) -> str:
        """Return a human-readable report of the differences."""
        if self.generic_diff is not None:
            return self.generic_diff.rstrip("\n")

        lines: list[str] = [f"Input type: {self.input_type}"]

        if not self.has_differences:
            lines.append("No differences detected.")
            return "\n".join(lines)

        rows = self._rows()
        width = max(
            len(_BEFORE_HEADER),
            len(_AFTER_HEADER),
            *(len(text) for row in rows.values() for text in row),
        )
        width = min(width, _MAX_COLUMN_WIDTH)

        lines.append(f"{_BEFORE_HEADER:<{width}} | {_AFTER_HEADER}")
        lines.append("-" * width + "-+-" + "-" * width)
        for key in sorted(rows):
            left, right = rows[key]
            lines.append(f"{_truncate(left, width):<{width}} | {_truncate(right, width)}")
        return "\n".join(lines)

    def _rows(self) -> dict[str, tuple[str, str]]:
        """Return key -> (before line, after line); an empty side means absent."""
        rows: dict[str, tuple[str, str]] = {}
        for key, value in self.added:
            rows[key] = ("", value)
        for key, value in self.removed:
            rows[key] = (value, "")
        for key, before_value, after_value in self.changed:
            rows[key] = (before_value, after_value)
        return rows


def compare(
    before: str,
    after: str,
    input_type: str | None = None,
    filename_hint: str = "",
) -> ComparisonResult:
    """Compare two CLI outputs of the same input type."""
    if input_type is None:
        input_type = detect_input_type(f"{before}\n{after}", filename_hint)

    if input_type == GENERIC_TYPE:
        return ComparisonResult(
            input_type=input_type,
            generic_diff="\n".join(
                difflib.unified_diff(
                    before.splitlines(),
                    after.splitlines(),
                    fromfile="before",
                    tofile="after",
                    lineterm="",
                )
            ),
        )

    before_entries = parse_entries(input_type, before)
    after_entries = parse_entries(input_type, after)

    added = [(key, after_entries[key]) for key in after_entries if key not in before_entries]
    removed = [(key, before_entries[key]) for key in before_entries if key not in after_entries]
    changed = [
        (key, before_entries[key], after_entries[key])
        for key in before_entries
        if key in after_entries
        and normalize_value(input_type, before_entries[key])
        != normalize_value(input_type, after_entries[key])
    ]
    added.sort()
    removed.sort()
    changed.sort()
    return ComparisonResult(input_type=input_type, added=added, removed=removed, changed=changed)
