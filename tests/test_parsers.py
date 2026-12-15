"""Tests for input type detection and parsing."""

from __future__ import annotations

from network_diff_check.detect import GENERIC_TYPE, detect_input_type
from network_diff_check.parsers import normalize_value, parse_entries

ROUTE_BEFORE = """Codes: L - local, C - connected, S - static, O - OSPF

Gateway of last resort is 192.168.1.1 to network 0.0.0.0

C    10.0.0.0/24 is directly connected, GigabitEthernet0/1
S    10.2.0.0/24 [1/0] via 192.168.1.254
O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2
"""

MAC_TABLE = """Mac Address Table
-------------------------------------------
Vlan    Mac Address       Type        Ports
----    -----------       --------
   1    001A.2B3C.4D5E    DYNAMIC     Gi0/1
  10    00:1b:2c:3d:4e:5f DYNAMIC     Gi0/2
"""

INTERFACE_STATUS = """Port      Name               Status       Vlan   Duplex Speed Type
Gi1/0/1   uplink             connected    trunk  a-full a-1000
Gi1/0/2                      notconnect   1      auto   auto
"""


def test_detect_from_filename_with_underscores():
    assert detect_input_type("", "before_show_ip_route.txt") == "show_ip_route"


def test_detect_from_content():
    assert detect_input_type("switch# show mac address-table\n" + MAC_TABLE) == "show_mac_address"


def test_detect_generic_when_unknown():
    assert detect_input_type("some random output", "capture.txt") == GENERIC_TYPE


def test_parse_ip_route_extracts_prefixes():
    entries = parse_entries("show_ip_route", ROUTE_BEFORE)
    assert set(entries) == {"10.0.0.0/24", "10.2.0.0/24", "10.3.0.0/24"}


def test_parse_mac_address_normalizes_case():
    entries = parse_entries("show_mac_address", MAC_TABLE)
    assert set(entries) == {"001a.2b3c.4d5e", "00:1b:2c:3d:4e:5f"}


def test_parse_interface_status_skips_header():
    entries = parse_entries("show_interface_status", INTERFACE_STATUS)
    assert set(entries) == {"Gi1/0/1", "Gi1/0/2"}
    assert entries["Gi1/0/1"].startswith("uplink")


def test_normalize_value_removes_age_timers_for_prefix_types():
    before = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2"
    after = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:15:00, GigabitEthernet0/2"

    assert normalize_value("show_ip_route", before) == normalize_value("show_ip_route", after)


def test_normalize_value_keeps_significant_differences():
    before = "O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitEthernet0/2"
    after = "O    10.3.0.0/24 [110/5] via 192.168.1.253, 00:12:34, GigabitEthernet0/2"

    assert normalize_value("show_ip_route", before) != normalize_value("show_ip_route", after)


def test_normalize_value_leaves_other_types_unchanged():
    before = "   1    001a.2b3c.4d5e    DYNAMIC     Gi0/1"
    after = "  1    001a.2b3c.4d5e    DYNAMIC     Gi0/1"

    assert normalize_value("show_mac_address", before) == normalize_value("show_mac_address", after)
    assert normalize_value("show_mac_address", before) == before.strip()
