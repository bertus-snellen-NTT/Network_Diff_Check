import re
import sys
from datetime import datetime
from pathlib import Path

INPUT_DIR = Path(__file__).resolve().parent / "input"
TERMINATOR = "EOF"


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
