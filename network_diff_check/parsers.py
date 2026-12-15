"""Parse network device CLI output into comparable entries."""

from __future__ import annotations

import re

PREFIX_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}\b")
DOTTED_MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{4}\.){2}[0-9A-Fa-f]{4}\b")
COLON_MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
INTERFACE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*\d+(?:/\d+)+)\s+(.*)$")


def parse_show_ip_route(content: str) -> dict[str, str]:
    """Return a mapping of route prefix -> full output line."""
    return _parse_prefix_lines(content)


def parse_show_ip_bgp(content: str) -> dict[str, str]:
    """Return a mapping of BGP prefix -> full output line."""
    return _parse_prefix_lines(content)


def parse_show_mac_address(content: str) -> dict[str, str]:
    """Return a mapping of (normalized) MAC address -> full output line."""
    entries: dict[str, str] = {}
    for line in content.splitlines():
        match = DOTTED_MAC_RE.search(line) or COLON_MAC_RE.search(line)
        if match:
            mac = match.group(0).lower()
            entries[mac] = line.strip()
    return entries


def parse_show_interface_status(content: str) -> dict[str, str]:
    """Return a mapping of interface name -> rest of the status line."""
    entries: dict[str, str] = {}
    for line in content.splitlines():
        match = INTERFACE_RE.match(line.strip())
        if match:
            entries[match.group(1)] = match.group(2).strip()
    return entries


_PARSERS = {
    "show_ip_route": parse_show_ip_route,
    "show_ip_bgp": parse_show_ip_bgp,
    "show_mac_address": parse_show_mac_address,
    "show_interface_status": parse_show_interface_status,
}


_PREFIX_TYPES = {"show_ip_route", "show_ip_bgp"}
_AGE_RE = re.compile(r"\b\d{1,2}:\d{2}:\d{2}\b")


def normalize_value(input_type: str, value: str) -> str:
    """Return the value reduced to its significant content for comparison.

    Dynamic fields such as age timers are removed, so an entry that only
    aged between two captures is not reported as changed.
    """
    value = value.strip()
    if input_type in _PREFIX_TYPES:
        value = " ".join(_AGE_RE.sub("", value).split())
    return value


def parse_entries(input_type: str, content: str) -> dict[str, str]:
    """Parse content into entries according to the input type."""
    parser = _PARSERS.get(input_type)
    if parser is None:
        raise ValueError(f"No parser for input type: {input_type}")
    return parser(content)


def _parse_prefix_lines(content: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    for line in content.splitlines():
        match = PREFIX_RE.search(line)
        if match:
            entries[match.group(0)] = line.strip()
    return entries
