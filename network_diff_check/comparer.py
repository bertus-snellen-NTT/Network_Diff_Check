"""Compare two CLI output files, taking the input type into account."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from network_diff_check.detect import GENERIC_TYPE, detect_input_type
from network_diff_check.parsers import normalize_value, parse_entries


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

        if self.added:
            lines.append(f"Added ({len(self.added)}):")
            for _, value in self.added:
                lines.append(f"  + {value}")
        if self.removed:
            lines.append(f"Removed ({len(self.removed)}):")
            for _, value in self.removed:
                lines.append(f"  - {value}")
        if self.changed:
            lines.append(f"Changed ({len(self.changed)}):")
            for key, before_value, after_value in self.changed:
                lines.append(f"  ~ {key}")
                lines.append(f"      before: {before_value}")
                lines.append(f"      after:  {after_value}")
        return "\n".join(lines)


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
