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
    assert result.changed == []


def test_compare_ip_route_age_only_change_is_not_a_difference():
    before = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2\n"
    after = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:15:00, GigabitEthernet0/2\n"

    result = compare(before, after, input_type="show_ip_route")

    assert not result.has_differences


def test_compare_ip_route_reports_real_attribute_changes():
    before = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2\n"
    after = "O    10.3.0.0/24 [110/5] via 192.168.1.254, 00:15:00, GigabitEthernet0/2\n"

    result = compare(before, after, input_type="show_ip_route")

    assert [key for key, _, _ in result.changed] == ["10.3.0.0/24"]
    assert result.changed[0][1] == before.strip()
    assert result.changed[0][2] == after.strip()


def test_compare_mac_entries_on_different_lines_is_not_a_difference():
    before = "   1    001a.2b3c.4d5e    DYNAMIC     Gi0/1\n  10    001b.2c3d.4e5f    DYNAMIC     Gi0/2\n"
    after = "  10    001b.2c3d.4e5f    DYNAMIC     Gi0/2\n   1    001a.2b3c.4d5e    DYNAMIC     Gi0/1\n"

    result = compare(before, after, input_type="show_mac_address")

    assert not result.has_differences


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


def test_render_report_shows_two_columns():
    before = ROUTE_BEFORE + "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2\n"
    after = (
        ROUTE_AFTER
        + "O    10.3.0.0/24 [110/5] via 192.168.1.253, 00:15:00, GigabitEthernet0/2\n"
    )
    result = compare(before, after, input_type="show_ip_route")
    report = result.render()
    lines = report.splitlines()

    assert "Input type: show_ip_route" in report
    header = lines[1]
    assert header.index("Before") < header.index("After")
    removed_row = next(line for line in lines if "10.2.0.0/24" in line)
    added_row = next(line for line in lines if "10.4.0.0/24" in line)
    changed_row = next(line for line in lines if "10.3.0.0/24" in line)
    assert removed_row.startswith("S    10.2.0.0/24")
    assert removed_row.rstrip().endswith("|")
    assert added_row.split("|")[0].strip() == ""
    assert "10.4.0.0/24" in added_row.split("|")[1]
    assert "[110/2]" in changed_row.split("|")[0]
    assert "[110/5]" in changed_row.split("|")[1]


def test_render_long_lines_are_truncated_to_column_width():
    before = "O    10.3.0.0/24 " + "x" * 150 + "\n"
    after = "O    10.3.0.0/24 " + "y" * 150 + "\n"

    report = compare(before, after, input_type="show_ip_route").render()
    data_lines = [line for line in report.splitlines() if "10.3.0.0/24" in line and "|" in line]

    assert len(data_lines) == 1
    left, right = data_lines[0].split("|", 1)
    assert left.rstrip().endswith("...")
    assert right.strip().endswith("...")
