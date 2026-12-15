import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

INPUT_DIR = Path(__file__).resolve().parent / "input"
DATA_DIR = Path(__file__).resolve().parent / "data"
MAC_DB = DATA_DIR / "mac_addresses.db"
TERMINATOR = "EOF"
MAC_RE = re.compile(
    r"^(?:[0-9a-f]{4}(?:\.[0-9a-f]{4}){2}|[0-9a-f]{2}(?::[0-9a-f]{2}){5}|[0-9a-f]{2}(?:-[0-9a-f]{2}){5})$",
    re.IGNORECASE,
)


def read_pasted_output() -> str:
    print(f"Paste the CLI output, then type {TERMINATOR} on a new line to finish:")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == TERMINATOR:
            break
        lines.append(line)
    return "\n".join(lines).strip("\n")


def detect_name(output: str) -> tuple[str, str]:
    first_line = output.splitlines()[0].strip() if output else ""
    match = re.match(r"^([\w.-]+)[#>]\s*(show\s+.+|display\s+.+)$", first_line, re.IGNORECASE)
    if match:
        return match.group(1), match.group(2)
    if first_line:
        return "", first_line
    return "", "cli_output"


def sanitize(value: str) -> str:
    value = re.sub(r"[^\w.-]+", "_", value.strip())
    return value.strip("_") or "unknown"


def build_filename(device: str, command: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    parts = [timestamp]
    if device:
        parts.append(sanitize(device))
    parts.append(sanitize(command))
    return "_".join(parts) + ".txt"


def list_input_files() -> list[Path]:
    if not INPUT_DIR.is_dir():
        return []
    return sorted(p for p in INPUT_DIR.iterdir() if p.is_file())


def is_mac_table_command(command: str) -> bool:
    return bool(re.search(r"mac[\s-]?address", command, re.IGNORECASE))


def parse_mac_table(content: str) -> list[dict]:
    entries = []
    for line in content.splitlines():
        line = line.strip().lstrip("*").strip()
        fields = line.split()
        if len(fields) < 4 or not fields[0].isdigit():
            continue
        vlan, mac, entry_type = fields[0], fields[1].lower(), fields[2]
        if not MAC_RE.match(mac):
            continue
        entries.append(
            {
                "vlan": int(vlan),
                "mac": mac,
                "type": entry_type,
                "port": " ".join(fields[3:]),
            }
        )
    return entries


def ask_phase() -> str | None:
    choice = input("Mark this capture as pre or post change? (1=pre, 2=post, Enter to skip): ").strip().lower()
    if choice in ("1", "pre", "p"):
        return "pre"
    if choice in ("2", "post", "o"):
        return "post"
    return None


def store_mac_entries(path: Path, content: str, device: str) -> None:
    entries = parse_mac_table(content)
    if not entries:
        print("  No MAC address entries recognized in this file.")
        return
    print(f"  Found {len(entries)} MAC address entries.")
    phase = ask_phase()
    if phase is None:
        print("  Skipped storing to database.")
        return

    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(MAC_DB) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mac_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT NOT NULL,
                device TEXT NOT NULL DEFAULT '',
                phase TEXT NOT NULL CHECK (phase IN ('pre', 'post')),
                vlan INTEGER NOT NULL,
                mac TEXT NOT NULL,
                entry_type TEXT,
                port TEXT,
                stored_at TEXT NOT NULL
            )
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(mac_entries)")}
        if "device" not in columns:
            conn.execute("ALTER TABLE mac_entries ADD COLUMN device TEXT NOT NULL DEFAULT ''")
        stored_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "DELETE FROM mac_entries WHERE source_file = ? AND phase = ?",
            (path.name, phase),
        )
        conn.executemany(
            """
            INSERT INTO mac_entries (source_file, device, phase, vlan, mac, entry_type, port, stored_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (path.name, device, phase, entry["vlan"], entry["mac"], entry["type"], entry["port"], stored_at)
                for entry in entries
            ],
        )
    print(f"  Stored {len(entries)} entries as '{phase}' in {MAC_DB}")


def analyze_file(path: Path) -> None:
    content = path.read_text(encoding="utf-8")
    device, command = detect_name(content)
    lines = content.splitlines()
    print(f"\nFile: {path.name}")
    print(f"  Device: {device or 'unknown'}")
    print(f"  Command: {command or 'unknown'}")
    print(f"  Lines: {len(lines)}")
    print(f"  First line: {lines[0] if lines else '(empty)'}")
    print(f"  Last line: {lines[-1] if lines else '(empty)'}")
    if command and is_mac_table_command(command):
        store_mac_entries(path, content, device)


def choose_and_analyze_files() -> int:
    files = list_input_files()
    if not files:
        print(f"No input files found in {INPUT_DIR}.")
        return 1

    print("\nAvailable input files:")
    for index, path in enumerate(files, start=1):
        print(f"  {index}. {path.name}")
    print("  a. Analyze all files")

    choice = input("Select a file number, 'a' for all, or press Enter to cancel: ").strip().lower()
    if not choice:
        print("Cancelled.")
        return 1
    if choice == "a":
        for path in files:
            analyze_file(path)
        return 0
    if not choice.isdigit() or not 1 <= int(choice) <= len(files):
        print("Invalid selection.")
        return 1
    analyze_file(files[int(choice) - 1])
    return 0


def capture_new_output() -> int:
    output = read_pasted_output()
    if not output.strip():
        print("No input received, nothing saved.")
        return 1

    device, command = detect_name(output)
    INPUT_DIR.mkdir(exist_ok=True)
    path = INPUT_DIR / build_filename(device, command)
    path.write_text(output + "\n", encoding="utf-8")
    print(f"Saved {path.stat().st_size} bytes to {path}")
    return 0


def main() -> int:
    print("What do you want to do?")
    print("  1. Paste new CLI output (saves to input dir)")
    print("  2. Analyze earlier input files")
    choice = input("Choose 1 or 2: ").strip()
    if choice == "1":
        return capture_new_output()
    if choice == "2":
        return choose_and_analyze_files()
    print("Invalid choice, expected 1 or 2.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
