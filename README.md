# Pre sets

The code will be in python, all dynamics file will be in the girignore.
All code will be committed in main, dont use branches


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

run the script and past the command output.

(the script will analyze data and store with an appropriate name in the input dir)

### 3. Locate IP addresses

Option 3 in the menu asks for no input. It correlates all pre-change data in the
database and takes the ARP table as the primary source. Every pre ARP entry is
shown on one line, per VRF, with:

- the MAC address of the IP and the switch port it is found on (when known)
- the routes for which this IP is the next hop (within the same VRF)
