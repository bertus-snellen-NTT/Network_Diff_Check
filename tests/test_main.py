"""Tests for the command line entry point."""

from __future__ import annotations

import main


def test_main_lists_input_files(capsys):
    exit_code = main.main(["--input-dir", "tests/data/basic"])

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Loaded 2 input file(s)" in output


def test_main_compare_reports_route_changes(capsys):
    exit_code = main.main(
        [
            "--input-dir",
            "tests/data/routes",
            "--compare",
            "before_show_ip_route.txt",
            "after_show_ip_route.txt",
        ]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Input type: show_ip_route" in output
    assert "+ O    10.4.0.0/24" in output
    assert "- S    10.2.0.0/24" in output
    assert "Changed" not in output


def test_main_compare_missing_file_returns_error(capsys):
    exit_code = main.main(
        [
            "--input-dir",
            "tests/data/routes",
            "--compare",
            "missing_before.txt",
            "after_show_ip_route.txt",
        ]
    )

    assert exit_code == 1
    assert "error:" in capsys.readouterr().err
