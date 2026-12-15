"""Tests for the typed comparison of two CLI outputs."""

from __future__ import annotations

from network_diff_check.comparer import compare
from network_diff_check.detect import GENERIC_TYPE

ROUTE_BEFORE = """C    10.0.0.0/24 is directly connected, GigabitEthernet0/1
S    10.2.0.0/24 [1/0] via 192.168.1.254
O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2
"""

ROUTE_AFTER = """C    10.0.0.0/24 is directly connected, GigabitEthernet0/1
O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:15:00, GigabitEthernet0/2
O    10.4.0.0/24 [110/3] via 192.168.1.253, 00:01:00, GigabitEthernet0/2
"""


def test_compare_ip_route_shows_added_and_removed_routes():
    result = compare(ROUTE_BEFORE, ROUTE_AFTER, input_type="show_ip_route")

    assert [key for key, _ in result.added] == ["10.4.0.0/24"]
    assert [key for key, _ in result.removed] == ["10.2.0.0/24"]
    assert [key for key, _, _ in result.changed] == ["10.3.0.0/24"]


def test_compare_ip_route_detects_type_from_content():
    content = ROUTE_BEFORE + "\nshow ip route\n"
    result = compare(content, content)

    assert result.input_type == "show_ip_route"
    assert not result.has_differences


def test_compare_identical_outputs_reports_no_differences():
    result = compare(ROUTE_BEFORE, ROUTE_BEFORE, input_type="show_ip_route")

    assert not result.has_differences
    assert "No differences detected." in result.render()


def test_compare_generic_falls_back_to_line_diff():
    result = compare("line1\nline2\n", "line1\nline3\n", input_type=GENERIC_TYPE)

    assert result.generic_diff is not None
    assert "-line2" in result.generic_diff
    assert "+line3" in result.generic_diff


def test_render_report_format():
    result = compare(ROUTE_BEFORE, ROUTE_AFTER, input_type="show_ip_route")
    report = result.render()

    assert "Input type: show_ip_route" in report
    assert "+ O    10.4.0.0/24" in report
    assert "- S    10.2.0.0/24" in report
    assert "~ 10.3.0.0/24" in report
