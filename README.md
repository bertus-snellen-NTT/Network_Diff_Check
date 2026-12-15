# Network_Diff_Check

This project analyzes cli output of network devices. 
It is meant to compare cli output from before, during and after a network change.
The differences should show the success of the change.

Expect "show interface status", "show mac address", "show ip route", "show ip bgp", etc

The code should be all python, with a clear requirements file. it should be portable when run in a venv.
The input of the cli output is expected to be in file is a input directory.

## How to use

### 1. Set up the environment

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Add your CLI output files

Place the captured CLI output from your network devices in the `input/` directory,
for example:

```text
input/before_show_ip_route.txt
input/after_show_ip_route.txt
```

Supported files are plain text files with extensions `.txt`, `.log`, `.out`,
`.cfg`, `.conf`, `.raw`, or no extension at all.

### 3. Run the tool

From the project root:

```bash
python main.py
```

This loads every file in the default `input/` directory and compares them
automatically. Files are grouped by their detected command type, and within a
group files named `before`, `during` and `after` (in that order) are compared as
consecutive pairs:

```text
Loaded 2 input file(s) from input:
  - after_show_ip_route.txt (42 lines)
  - before_show_ip_route.txt (42 lines)

Comparing before_show_ip_route.txt -> after_show_ip_route.txt
Input type: show_ip_route
Before                                                            | After
------------------------------------------------------------------+------------------------------------------------------------------
S    10.2.0.0/24 [1/0] via 192.168.1.254                          |
                                                                  | O    10.4.0.0/24 [110/3] via 192.168.1.253, 00:01:00, GigabitE...
```

Files of a type captured only once are listed but not compared.

### Options

```bash
python main.py --help
```

- `--input-dir <path>`: use a different directory instead of `input/`
- `--print`: also print the full content of each loaded file

Example:

```bash
python main.py --input-dir captures/pre-change --print
```

### Exit codes

- `0`: input files were loaded successfully
- `1`: the input directory does not exist, cannot be read, or contains no input files

### Comparing two files

By default the tool compares the files of each detected input type itself. Use
`--compare BEFORE AFTER` to compare exactly two input files, for example to
compare captures that live in different directories. The tool detects the
command type (from the file names or the output itself) and reports typed
differences instead of a plain file diff:

```bash
python main.py --compare before_show_ip_route.txt after_show_ip_route.txt
```

Example output for `show ip route`:

```text
Comparing before_show_ip_route.txt -> after_show_ip_route.txt
Input type: show_ip_route
Before                                                            | After
------------------------------------------------------------------+------------------------------------------------------------------
S    10.2.0.0/24 [1/0] via 192.168.1.254                          |
O    10.3.0.0/24 [110/2] via 192.168.1.253, 00:12:34, GigabitE... | O    10.3.0.0/24 [110/5] via 192.168.1.253, 00:15:00, GigabitE...
                                                                  | O    10.4.0.0/24 [110/3] via 192.168.1.253, 00:01:00, GigabitE...
```

The report is a two-column table: the left column shows the before file, the
right column the after file.

- A line only in the left column was removed (present before, absent after).
- A line only in the right column was added.
- A row with both columns filled changed between the two captures.

Only content differences are reported:

- Entries are matched by their key (route prefix, MAC address, interface, ...),
  so an entry that moved to a different line in the file is not a difference.
- Dynamic fields such as route/BGP age timers are ignored: a route that only
  aged between two captures is not reported as changed.
- An entry is "Changed" only when a significant attribute differs, for example
  a next-hop, metric, VLAN, port, or interface status.

Recognized command types:

| Command type             | Keyed on          | Reports                     |
| ------------------------ | ----------------- | --------------------------- |
| `show ip route`          | route prefix      | added/removed/changed routes |
| `show ip bgp`            | prefix            | added/removed/changed prefixes |
| `show mac address`       | MAC address       | added/removed/changed entries |
| `show interface status`  | interface name    | added/removed/changed status |
| anything else            | —                 | plain unified line diff     |

File names are resolved against the input directory, so passing only the file
name is enough; absolute or relative paths to files outside `input/` also work.
