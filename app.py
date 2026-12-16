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
    return "", ""


def prompt_device_name() -> str:
    return input("Device name not detected, enter it (Enter to leave unknown): ").strip()


COMMAND_TYPE_CHOICES = {
    "1": "show mac address-table",
    "2": "show ip route",
    "3": "show ip arp",
}


def prompt_command_type() -> str:
    print("Command type not detected. What does this output contain?")
    print("  1. show mac address-table")
    print("  2. show ip route")
    print("  3. show ip arp")
    choice = input("Choose 1-3, or press Enter to skip: ").strip().lower()
    return COMMAND_TYPE_CHOICES.get(choice, "")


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


def is_ip_route_command(command: str) -> bool:
    return bool(re.search(r"ip\s+route(\s|$)", command, re.IGNORECASE))


def is_ip_arp_command(command: str) -> bool:
    return bool(re.search(r"ip\s+arp(\s|$)", command, re.IGNORECASE))


def is_supported_command(command: str) -> bool:
    return is_mac_table_command(command) or is_ip_route_command(command) or is_ip_arp_command(command)


def resolve_metadata(content: str) -> tuple[str, str]:
    device, command = detect_name(content)
    if not device:
        device = prompt_device_name()
    if not is_supported_command(command):
        command = prompt_command_type()
    return device, command


def store_capture(path: Path, content: str, device: str, command: str) -> None:
    if is_mac_table_command(command):
        store_mac_entries(path, content, device)
    elif is_ip_route_command(command):
        store_ip_routes(path, content, device, command)
    elif is_ip_arp_command(command):
        store_ip_arp(path, content, device, command)
    else:
        print("  Nothing to store: no command type selected.")


def route_vrf(command: str) -> str:
    match = re.search(r"vrf\s+(\S+)", command, re.IGNORECASE)
    return match.group(1) if match else "default"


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


def parse_ip_route(content: str) -> list[dict]:
    entries = []
    for line in content.splitlines():
        line = line.strip()
        match = re.match(
            r"^(\*?)([A-Za-z])\s+(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})\s+(.*)$",
            line,
        )
        if not match:
            continue
        code, prefix, rest = match.group(2), match.group(3), match.group(4)
        metric_match = re.search(r"\[(\d+/\d+)\]", rest)
        hop_match = re.search(r"via\s+(\d{1,3}(?:\.\d{1,3}){3})", rest)
        connected_match = re.search(r"connected,\s*(\S+)", rest)
        interface = connected_match.group(1) if connected_match else None
        if interface is None and hop_match:
            tail_match = re.search(r"via\s+\S+,\s*([A-Za-z][\w./:-]*)\s*$", rest)
            if tail_match:
                interface = tail_match.group(1)
        entries.append(
            {
                "ip": prefix,
                "protocol": code,
                "metric": metric_match.group(1) if metric_match else None,
                "next_hop": hop_match.group(1) if hop_match else None,
                "interface": interface,
            }
        )
    return entries


def store_ip_routes(path: Path, content: str, device: str, command: str) -> None:
    entries = parse_ip_route(content)
    if not entries:
        print("  No ip route entries recognized in this file.")
        return
    vrf = route_vrf(command)
    print(f"  Found {len(entries)} routes (vrf: {vrf}).")
    phase = ask_phase()
    if phase is None:
        print("  Skipped storing to database.")
        return

    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(MAC_DB) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ip_routes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT NOT NULL,
                host TEXT NOT NULL DEFAULT '',
                phase TEXT NOT NULL CHECK (phase IN ('pre', 'post')),
                vrf TEXT NOT NULL DEFAULT 'default',
                ip TEXT NOT NULL,
                mac TEXT,
                protocol TEXT,
                next_hop TEXT,
                interface TEXT,
                metric TEXT,
                stored_at TEXT NOT NULL
            )
            """
        )
        stored_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "DELETE FROM ip_routes WHERE source_file = ? AND phase = ?",
            (path.name, phase),
        )
        conn.executemany(
            """
            INSERT INTO ip_routes (source_file, host, phase, vrf, ip, mac, protocol, next_hop, interface, metric, stored_at)
            VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
            """,
            [
                (
                    path.name,
                    device,
                    phase,
                    vrf,
                    entry["ip"],
                    entry["protocol"],
                    entry["next_hop"],
                    entry["interface"],
                    entry["metric"],
                    stored_at,
                )
                for entry in entries
            ],
        )
    print(f"  Stored {len(entries)} routes as '{phase}' in {MAC_DB}")


def parse_ip_arp(content: str) -> list[dict]:
    entries = []
    for line in content.splitlines():
        fields = line.split()
        if len(fields) < 5 or fields[0].lower() != "internet":
            continue
        mac = fields[3].lower()
        if not MAC_RE.match(mac):
            continue
        entries.append(
            {
                "ip": fields[1],
                "mac": mac,
                "age": fields[2],
                "encap": fields[4],
                "interface": fields[5] if len(fields) > 5 else None,
            }
        )
    return entries


def store_ip_arp(path: Path, content: str, device: str, command: str) -> None:
    entries = parse_ip_arp(content)
    if not entries:
        print("  No ip arp entries recognized in this file.")
        return
    vrf = route_vrf(command)
    print(f"  Found {len(entries)} ARP entries (vrf: {vrf}).")
    phase = ask_phase()
    if phase is None:
        print("  Skipped storing to database.")
        return

    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(MAC_DB) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ip_arp_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT NOT NULL,
                host TEXT NOT NULL DEFAULT '',
                phase TEXT NOT NULL CHECK (phase IN ('pre', 'post')),
                vrf TEXT NOT NULL DEFAULT 'default',
                ip TEXT NOT NULL,
                mac TEXT,
                age TEXT,
                encap TEXT,
                interface TEXT,
                stored_at TEXT NOT NULL
            )
            """
        )
        stored_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "DELETE FROM ip_arp_entries WHERE source_file = ? AND phase = ?",
            (path.name, phase),
        )
        conn.executemany(
            """
            INSERT INTO ip_arp_entries (source_file, host, phase, vrf, ip, mac, age, encap, interface, stored_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    path.name,
                    device,
                    phase,
                    vrf,
                    entry["ip"],
                    entry["mac"],
                    entry["age"],
                    entry["encap"],
                    entry["interface"],
                    stored_at,
                )
                for entry in entries
            ],
        )
    print(f"  Stored {len(entries)} ARP entries as '{phase}' in {MAC_DB}")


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


def normalize_mac(mac: str | None) -> str:
    return re.sub(r"[.:-]", "", (mac or "").lower())


def fetch_pre_arp_entries(conn: sqlite3.Connection) -> list[dict]:
    sql = (
        "SELECT host, vrf, ip, mac, age, encap, interface FROM ip_arp_entries "
        "WHERE phase = 'pre' ORDER BY vrf, ip"
    )
    columns = ("host", "vrf", "ip", "mac", "age", "encap", "interface")
    return [dict(zip(columns, row)) for row in conn.execute(sql)]


def fetch_mac_entries(conn: sqlite3.Connection, phase: str, mac: str) -> list[dict]:
    target = normalize_mac(mac)
    if not target:
        return []
    sql = "SELECT device, vlan, mac, entry_type, port FROM mac_entries WHERE phase = ?"
    columns = ("device", "vlan", "mac", "entry_type", "port")
    return [
        dict(zip(columns, row))
        for row in conn.execute(sql, (phase,))
        if normalize_mac(row[2]) == target
    ]


def fetch_next_hop_routes(conn: sqlite3.Connection, vrf: str, ip: str) -> list[dict]:
    sql = (
        "SELECT host, ip, protocol, interface, metric FROM ip_routes "
        "WHERE phase = 'pre' AND vrf = ? AND next_hop = ? ORDER BY ip"
    )
    columns = ("host", "ip", "protocol", "interface", "metric")
    return [dict(zip(columns, row)) for row in conn.execute(sql, (vrf, ip))]


def arp_static_vlan(entry: dict) -> int | None:
    if (entry["age"] or "").strip().lower() not in ("-", "static"):
        return None
    match = re.match(r"[Vv]lan(\d+)$", (entry["interface"] or "").strip())
    return int(match.group(1)) if match else None


def format_arp_line(conn: sqlite3.Connection, entry: dict) -> str:
    parts = [f"vrf {entry['vrf']}", f"ip {entry['ip']}", f"mac {entry['mac'] or '?'}"]
    static_vlan = arp_static_vlan(entry)
    if static_vlan is not None:
        parts.append("static")
    elif entry["age"]:
        parts.append(f"age {entry['age']}")
    if entry["interface"]:
        parts.append(f"intf {entry['interface']}")
    parts.append(f"device {entry['host'] or 'unknown'}")
    matches = fetch_mac_entries(conn, "pre", entry["mac"])
    if static_vlan is not None:
        matches = [match for match in matches if match["vlan"] == static_vlan]
    if matches:
        ports = "; ".join(
            f"{match['port']} (vlan {match['vlan']}, device {match['device'] or 'unknown'})"
            for match in matches
        )
        parts.append(f"port {ports}")
    elif static_vlan is not None:
        parts.append(f"no mac entry in vlan {static_vlan}")
    routes = fetch_next_hop_routes(conn, entry["vrf"], entry["ip"])
    if routes:
        hops = "; ".join(
            f"{route['ip']} proto {route['protocol'] or '?'}"
            + (f" intf {route['interface']}" if route["interface"] else "")
            + f" device {route['host'] or 'unknown'}"
            for route in routes
        )
        parts.append(f"next-hop for {hops}")
    return " | ".join(parts)


def locate_ips_in_database() -> int:
    if not MAC_DB.exists():
        print(f"No database found at {MAC_DB}. Store some captures first.")
        return 1

    with sqlite3.connect(MAC_DB) as conn:
        try:
            arp_entries = fetch_pre_arp_entries(conn)
        except sqlite3.OperationalError as error:
            print(f"Could not read the database: {error}")
            return 1

        if not arp_entries:
            print("No pre-change ARP entries found in the database.")
            return 1

        print(f"ARP entries as 'pre', with port and next-hop route where known ({len(arp_entries)} entries):")
        seen = set()
        for entry in arp_entries:
            line = format_arp_line(conn, entry)
            if line in seen:
                continue
            seen.add(line)
            print(f"  {line}")
    return 0


def analyze_file(path: Path) -> None:
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    print(f"\nFile: {path.name}")
    print(f"  Lines: {len(lines)}")
    print(f"  First line: {lines[0] if lines else '(empty)'}")
    print(f"  Last line: {lines[-1] if lines else '(empty)'}")
    device, command = resolve_metadata(content)
    print(f"  Device: {device or 'unknown'}")
    print(f"  Command: {command or 'unknown'}")
    store_capture(path, content, device, command)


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

    device, command = resolve_metadata(output)

    INPUT_DIR.mkdir(exist_ok=True)
    path = INPUT_DIR / build_filename(device, command)
    path.write_text(output + "\n", encoding="utf-8")
    print(f"Saved {path.stat().st_size} bytes to {path}")

    choice = input("Add this capture to the database now? (y/N): ").strip().lower()
    if choice in ("y", "yes"):
        store_capture(path, output, device, command)
    else:
        print("Skipped storing to database. Analyze it later from the input dir.")
    return 0


def main() -> int:
    print("What do you want to do?")
    print("  1. Paste new CLI output (saves to input dir)")
    print("  2. Analyze earlier input files")
    print("  3. Locate IP addresses (pre arp, mac table and next-hop routes)")
    choice = input("Choose 1, 2 or 3: ").strip()
    if choice == "1":
        return capture_new_output()
    if choice == "2":
        return choose_and_analyze_files()
    if choice == "3":
        return locate_ips_in_database()
    print("Invalid choice, expected 1, 2 or 3.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
