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


def parse_prefix(prefix: str) -> tuple[list[int], int] | None:
    match = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3})/(\d{1,2})$", prefix)
    if not match:
        return None
    octets = [int(octet) for octet in match.group(1).split(".")]
    length = int(match.group(2))
    if any(octet > 255 for octet in octets) or length > 32:
        return None
    return octets, length


def is_valid_ip(ip: str) -> bool:
    octets = ip.split(".")
    return len(octets) == 4 and all(octet.isdigit() and 0 <= int(octet) <= 255 for octet in octets)


def ip_in_prefix(ip: str, prefix: str) -> bool:
    parsed = parse_prefix(prefix)
    if not parsed or not is_valid_ip(ip):
        return False
    octets, length = parsed
    ip_bits = "".join(f"{int(octet):08b}" for octet in ip.split("."))
    prefix_bits = "".join(f"{octet:08b}" for octet in octets)
    return ip_bits[:length] == prefix_bits[:length]


def best_route_for_ip(routes: list[dict], ip: str) -> dict | None:
    best = None
    best_length = -1
    for route in routes:
        parsed = parse_prefix(route["ip"])
        if not parsed or not ip_in_prefix(ip, route["ip"]):
            continue
        if parsed[1] > best_length:
            best = route
            best_length = parsed[1]
    return best


def query_phase() -> str | None:
    choice = input("Query pre or post data? (1=pre, 2=post, Enter to cancel): ").strip().lower()
    if choice in ("1", "pre", "p"):
        return "pre"
    if choice in ("2", "post", "o"):
        return "post"
    return None


def fetch_arp_for_ip(conn: sqlite3.Connection, ip: str, phase: str, device: str) -> list[dict]:
    sql = "SELECT host, vrf, mac, age, encap, interface, source_file FROM ip_arp_entries WHERE ip = ? AND phase = ?"
    params: list[str] = [ip, phase]
    if device:
        sql += " AND host = ?"
        params.append(device)
    sql += " ORDER BY stored_at DESC"
    columns = ("host", "vrf", "mac", "age", "encap", "interface", "source_file")
    return [dict(zip(columns, row)) for row in conn.execute(sql, params)]


def fetch_routes(conn: sqlite3.Connection, phase: str, vrf: str, device: str) -> list[dict]:
    sql = "SELECT host, ip, protocol, next_hop, interface, metric FROM ip_routes WHERE phase = ? AND vrf = ?"
    params: list[str] = [phase, vrf]
    if device:
        sql += " AND host = ?"
        params.append(device)
    columns = ("host", "ip", "protocol", "next_hop", "interface", "metric")
    return [dict(zip(columns, row)) for row in conn.execute(sql, params)]


def fetch_arp_for_ip_in_vrf(conn: sqlite3.Connection, ip: str, phase: str, vrf: str, device: str) -> list[dict]:
    sql = (
        "SELECT host, vrf, mac, age, encap, interface, source_file FROM ip_arp_entries "
        "WHERE ip = ? AND phase = ? AND vrf = ?"
    )
    params: list[str] = [ip, phase, vrf]
    if device:
        sql += " AND host = ?"
        params.append(device)
    sql += " ORDER BY stored_at DESC"
    columns = ("host", "vrf", "mac", "age", "encap", "interface", "source_file")
    return [dict(zip(columns, row)) for row in conn.execute(sql, params)]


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


def choose_vrf(vrfs: list[str]) -> str | None:
    if len(vrfs) == 1:
        return vrfs[0]
    print(f"  ARP entries for this IP exist in multiple VRFs: {', '.join(vrfs)}")
    choice = input("  Which VRF do you want to trace? (Enter to cancel): ").strip()
    return choice if choice in vrfs else None


def prompt_vrf_without_arp(ip: str) -> str | None:
    choice = input(f"No ARP entry for {ip}. VRF for the route lookup (Enter for default): ").strip()
    return choice or "default"


def describe_arp(entry: dict) -> str:
    parts = [f"mac {entry['mac'] or '?'}"]
    if entry["age"]:
        parts.append(f"age {entry['age']}")
    if entry["interface"]:
        parts.append(f"interface {entry['interface']}")
    parts.append(f"device {entry['host'] or 'unknown'}")
    return ", ".join(parts)


def describe_mac_match(match: dict) -> str:
    parts = [f"vlan {match['vlan']}", f"port {match['port'] or '?'}"]
    if match["entry_type"]:
        parts.append(f"type {match['entry_type']}")
    parts.append(f"device {match['device'] or 'unknown'}")
    return ", ".join(parts)


def print_mac_matches(matches: list[dict]) -> None:
    if not matches:
        print("    No matching entry in the mac address-table data.")
        return
    for match in matches:
        print(f"    MAC table: {describe_mac_match(match)}")


def locate_ip_in_database() -> int:
    if not MAC_DB.exists():
        print(f"No database found at {MAC_DB}. Store some captures first.")
        return 1

    ip = input("IP address to locate: ").strip()
    if not is_valid_ip(ip):
        print(f"'{ip}' is not a valid IPv4 address.")
        return 1
    phase = query_phase()
    if phase is None:
        print("Cancelled.")
        return 1
    device = input("Limit ARP and route lookups to one device (Enter for all devices): ").strip()

    with sqlite3.connect(MAC_DB) as conn:
        try:
            arp_entries = fetch_arp_for_ip(conn, ip, phase, device)
        except sqlite3.OperationalError as error:
            print(f"Could not read the database: {error}")
            return 1

        if not arp_entries:
            vrf = prompt_vrf_without_arp(ip)
            if vrf is None:
                print("Cancelled.")
                return 1
        else:
            vrfs = sorted({entry["vrf"] for entry in arp_entries})
            vrf = choose_vrf(vrfs)
            if vrf is None:
                print("Cancelled.")
                return 1
            arp_entries = [entry for entry in arp_entries if entry["vrf"] == vrf]

        routes = fetch_routes(conn, phase, vrf, device)
        route = best_route_for_ip(routes, ip)

        if not arp_entries and route is None:
            scope = f" on device '{device}'" if device else ""
            print(f"No ARP entry or route for {ip} found in vrf {vrf} as '{phase}'{scope}.")
            return 1

        print(f"\nLocation of {ip} (phase: {phase}, vrf: {vrf}):")
        for entry in arp_entries:
            print(f"  ARP: {describe_arp(entry)} (from {entry['source_file']})")
            matches = fetch_mac_entries(conn, phase, entry["mac"])
            print_mac_matches(matches)

        if route is None:
            print(f"  Route: no route for {ip} found in vrf {vrf}.")
        else:
            network = route["ip"]
            details = [f"protocol {route['protocol'] or '?'}"]
            if route["next_hop"]:
                details.append(f"next-hop {route['next_hop']}")
            if route["interface"]:
                details.append(f"interface {route['interface']}")
            if route["metric"]:
                details.append(f"metric {route['metric']}")
            details.append(f"device {route['host'] or 'unknown'}")
            print(f"  Route: {network} via {', '.join(details)}")

            next_hop = route["next_hop"]
            if next_hop:
                hop_arp_entries = fetch_arp_for_ip_in_vrf(conn, next_hop, phase, vrf, device)
                if not hop_arp_entries:
                    print(f"    Next hop {next_hop}: no ARP entry in vrf {vrf} as '{phase}'.")
                for hop_entry in hop_arp_entries:
                    print(f"    Next hop {next_hop}: {describe_arp(hop_entry)}")
                    hop_matches = fetch_mac_entries(conn, phase, hop_entry["mac"])
                    print_mac_matches(hop_matches)
            else:
                print("    Next hop: none (connected route).")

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
    print("  3. Locate an IP (arp + mac table + route next-hop)")
    choice = input("Choose 1, 2 or 3: ").strip()
    if choice == "1":
        return capture_new_output()
    if choice == "2":
        return choose_and_analyze_files()
    if choice == "3":
        return locate_ip_in_database()
    print("Invalid choice, expected 1, 2 or 3.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
