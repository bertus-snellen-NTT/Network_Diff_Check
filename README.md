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

This loads every file in the default `input/` directory and reports what was loaded:

```text
Loaded 2 input file(s) from input:
  - after_show_ip_route.txt (42 lines)
  - before_show_ip_route.txt (42 lines)
```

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
