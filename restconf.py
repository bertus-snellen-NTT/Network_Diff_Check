import base64
import getpass
import json
import ssl
import sys
import urllib.error
import urllib.request


RESTCONF_PORT = 443
ROOT_PATH = "/restconf/"
NATIVE_PATH = "/restconf/data/Cisco-IOS-XE-native:native?content=config"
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
            if "json" in response.headers.get("Content-Type", ""):
                return response.status, json.loads(body)
            return response.status, body
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")
    except urllib.error.URLError as error:
        raise ConnectionError(f"Could not reach {ip}: {error.reason}") from error


def print_data(data) -> None:
    if isinstance(data, (dict, list)):
        print(json.dumps(data, indent=2))
    else:
        print(data)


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
        if _:
            print(f"Device response: {_}")
        print(
            "Check that RESTCONF is enabled on the switch:"
            " 'restconf' in configuration mode and 'ip http secure-server'."
        )
        return 1

    print(f"Connected to {ip} (HTTP {status})")
    status, data = restconf_get(ip, NATIVE_PATH, username, password)
    if status != 200:
        print(f"Could not read the running config, HTTP {status}")
        if data:
            print(f"Device response: {data}")
        return 1

    print("\nRunning configuration (Cisco-IOS-XE-native:native):\n")
    print_data(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
