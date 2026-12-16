import base64
import getpass
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request


RESTCONF_PORT = 443
ROOT_PATH = "/restconf/"
MAC_TABLE_PATHS = [
    "/restconf/data/Cisco-IOS-XE-l2vpn-oper:l2vpn-forwarding/nodes/node/mac-table",
    "/restconf/data/Cisco-IOS-XE-matm-oper:matm-mac-table",
]
L2VPN_FORWARDING_PATH = "/restconf/data/Cisco-IOS-XE-l2vpn-oper:l2vpn-forwarding"
YANG_LIBRARY_PATH = "/restconf/data/ietf-yang-library:modules-state/module?fields=keyword"
YANG_LIBRARY_PATH_PLAIN = "/restconf/data/ietf-yang-library:modules-state/module"
TIMEOUT_SECONDS = 10


def prompt_ip() -> str:
    while True:
        ip = input("Enter the IP address of the Cisco switch: ").strip()
        if ip:
            return ip
        print("An IP address is required.")


def prompt_credentials() -> tuple[str, str]:
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")
    return username, password


def restconf_get(ip: str, path: str, username: str, password: str) -> tuple[int, dict | str]:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    request = urllib.request.Request(
        f"https://{ip}:{RESTCONF_PORT}{path}",
        headers={
            "Accept": "application/yang-data+json",
            "Authorization": f"Basic {token}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response:
            body = response.read().decode()
            try:
                return response.status, json.loads(body)
            except json.JSONDecodeError:
                return response.status, body
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")
    except urllib.error.URLError as error:
        raise ConnectionError(f"Could not reach {ip}: {error.reason}") from error


def find_key(entry: dict, names: tuple[str, ...]):
    lowered = {key.lower(): value for key, value in entry.items()}
    for name in names:
        if name in lowered:
            return lowered[name]
    return ""


def extract_entries(data) -> list[dict]:
    if not isinstance(data, dict):
        return []

    entries: list[dict] = []
    stack = [data]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            if "mac-entry" in current and isinstance(current["mac-entry"], list):
                entries.extend(item for item in current["mac-entry"] if isinstance(item, dict))
            else:
                stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return entries


def print_mac_table(entries: list[dict]) -> None:
    rows = []
    for entry in entries:
        vlan = find_key(entry, ("vlan", "vlan-id", "vlan-id-or-0", "vlan-name"))
        mac = find_key(entry, ("address", "mac-address", "mac"))
        interfaces = find_key(entry, ("interface", "interfaces", "physical-interface", "ports"))
        if isinstance(interfaces, list):
            names = []
            for item in interfaces:
                names.append(item if isinstance(item, str) else str(find_key(item, ("name", "interface"))))
            interfaces = ",".join(n for n in names if n and n != "{}")
        rows.append((str(vlan), str(mac), str(interfaces)))

    rows.sort(key=lambda row: (row[0], row[1]))
    width = (
        max(len("VLAN"), *(len(row[0]) for row in rows)),
        max(len("MAC Address"), *(len(row[1]) for row in rows)),
        max(len("Interfaces"), *(len(row[2]) for row in rows)),
    )
    header = f"{'VLAN':<{width[0]}}  {'MAC Address':<{width[1]}}  Interfaces"
    print(header)
    print("-" * len(header))
    for vlan, mac, interfaces in rows:
        print(f"{vlan:<{width[0]}}  {mac:<{width[1]}}  {interfaces}")
    print(f"\nTotal MAC entries: {len(rows)}")


def list_yang_modules(ip: str, username: str, password: str) -> list[str]:
    data = None
    status = 0
    for path in (YANG_LIBRARY_PATH, YANG_LIBRARY_PATH_PLAIN):
        status, data = restconf_get(ip, path, username, password)
        if status == 200 and isinstance(data, dict):
            break
        if data:
            print(f"  {path} -> HTTP {status}: {str(data)[:200]}")

    if status != 200 or not isinstance(data, dict):
        print(f"Could not list YANG modules (HTTP {status})")
        return []

    modules = data.get("ietf-yang-library:modules-state", {}).get("module", [])
    keywords = sorted(
        {
            module.get("keyword", "")
            for module in modules
            if isinstance(module, dict) and module.get("keyword")
        }
    )
    relevant = [
        keyword
        for keyword in keywords
        if "l2vpn" in keyword.lower()
        or "matm" in keyword.lower()
        or ("mac" in keyword.lower() and keyword.lower().endswith("-oper"))
    ]
    if relevant:
        print("MAC/l2vpn related YANG modules on this device:")
        for keyword in relevant:
            print(f"  {keyword}")
    else:
        print("No l2vpn/mac related YANG modules found. Available -oper modules:")
        for keyword in keywords:
            if keyword.lower().endswith("-oper"):
                print(f"  {keyword}")
    return relevant


def find_mac_table_path(data) -> str | None:
    def descend(obj, segments) -> list[str] | None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                short = key.split(":")[-1]
                if "mac-table" in short.lower():
                    return segments + [key]
                found = descend(value, segments + [key])
                if found:
                    return found
        elif isinstance(obj, list):
            for item in obj:
                if not isinstance(item, dict):
                    continue
                key_value = item.get("id") or item.get("name")
                keyed = segments
                if key_value is not None and segments:
                    last = segments[-1]
                    keyed = segments[:-1] + [f"{last}={urllib.parse.quote(str(key_value), safe='')}"]
                found = descend(item, keyed)
                if found:
                    return found
        return None

    segments = descend(data, [])
    if not segments:
        return None
    return "/restconf/data/" + "/".join(segments)


def discover_mac_table_path(ip: str, username: str, password: str) -> str | None:
    relevant = list_yang_modules(ip, username, password)
    if "Cisco-IOS-XE-l2vpn-oper" not in relevant:
        return None

    print("\nWalking the l2vpn-forwarding tree to locate the MAC table ...")
    status, data = restconf_get(ip, L2VPN_FORWARDING_PATH + "?depth=4", username, password)
    if status != 200:
        print(f"Could not read l2vpn-forwarding (HTTP {status})")
        return None
    return find_mac_table_path(data)


def main() -> int:
    ip = prompt_ip()
    username, password = prompt_credentials()

    print(f"\nTesting RESTCONF connection to {ip} ...")
    try:
        status, _ = restconf_get(ip, ROOT_PATH, username, password)
    except ConnectionError as error:
        print(error)
        return 1

    if status != 200:
        print(f"RESTCONF request failed with HTTP {status}")
        print(
            "Check that RESTCONF is enabled on the switch:"
            " 'restconf' in configuration mode and 'ip http secure-server'."
        )
        return 1

    print(f"Connected to {ip} (HTTP {status})")

    data = None
    used_path = ""
    for path in MAC_TABLE_PATHS:
        print(f"\nFetching MAC address table from {path} ...")
        status, data = restconf_get(ip, path, username, password)
        if status == 200:
            used_path = path
            break
        if data:
            print(f"  HTTP {status}: {data}")

    if status != 200:
        used_path = discover_mac_table_path(ip, username, password) or ""
        if not used_path:
            print("\nCould not locate a MAC address table on this device.")
            return 1
        print(f"\nFetching MAC address table from {used_path} ...")
        status, data = restconf_get(ip, used_path, username, password)
        if status != 200:
            print(f"HTTP {status}: {data}")
            return 1

    print(f"\nMAC address table ({used_path}):\n")
    entries = extract_entries(data)
    if not entries:
        print(json.dumps(data, indent=2))
        return 0
    print_mac_table(entries)
    return 0


if __name__ == "__main__":
    sys.exit(main())
