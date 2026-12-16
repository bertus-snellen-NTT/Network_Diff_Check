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

### 3. Locate an IP

Option 3 in the menu correlates the stored tables to find where an IP address is connected:

- The ARP table gives the MAC address of the IP, per VRF.
- The MAC address table maps that MAC to a switch port.
- The route table (always looked up in the same VRF as the ARP entry) gives the
  next hop, whose MAC and port are resolved the same way.
