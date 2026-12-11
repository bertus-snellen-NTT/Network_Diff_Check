"""Tests for the input loader."""

from __future__ import annotations

import pytest

from network_diff_check.exceptions import InputNotFoundError
from network_diff_check.input_loader import discover_input_files, load_inputs


def _make_input_dir(tmp_path, files: dict[str, str]):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    for name, content in files.items():
        (input_dir / name).write_text(content, encoding="utf-8")
    return input_dir


def test_discover_finds_text_files(tmp_path):
    input_dir = _make_input_dir(
        tmp_path,
        {
            "before_show_ip_route.txt": "Routes\n",
            "after_show_mac_address.log": "Macs\n",
        },
    )

    files = discover_input_files(input_dir)

    assert [path.name for path in files] == [
        "after_show_mac_address.log",
        "before_show_ip_route.txt",
    ]


def test_discover_raises_when_directory_missing(tmp_path):
    with pytest.raises(InputNotFoundError):
        discover_input_files(tmp_path / "missing")


def test_load_inputs_returns_name_to_content(tmp_path):
    input_dir = _make_input_dir(tmp_path, {"before.txt": "line1\nline2\n"})

    inputs = load_inputs(input_dir)

    assert inputs == {"before.txt": "line1\nline2\n"}


def test_load_inputs_empty_directory(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()

    assert load_inputs(input_dir) == {}
