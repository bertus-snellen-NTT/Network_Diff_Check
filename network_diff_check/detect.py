"""Detect the CLI command type of an input file."""

from __future__ import annotations

import re

GENERIC_TYPE = "generic"

_TYPE_PATTERNS = [
    ("show_ip_route", re.compile(r"show[\s_-]+ip[\s_-]+route", re.IGNORECASE)),
    ("show_ip_bgp", re.compile(r"show[\s_-]+ip[\s_-]+bgp", re.IGNORECASE)),
    ("show_mac_address", re.compile(r"show[\s_-]+mac[\s_-]+address", re.IGNORECASE)),
    ("show_interface_status", re.compile(r"show[\s_-]+interfaces?[\s_-]+status", re.IGNORECASE)),
]


def detect_input_type(content: str, filename: str = "") -> str:
    """Return the input type detected from the filename or the content."""
    haystacks = (filename, content)
    for input_type, pattern in _TYPE_PATTERNS:
        if any(pattern.search(haystack) for haystack in haystacks):
            return input_type
    return GENERIC_TYPE
