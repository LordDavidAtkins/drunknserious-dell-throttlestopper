#!/usr/bin/env python3
"""
DrunkNseriouS' Dell Throttlestopper (v1.1.2)
Clears false BD PROCHOT, the firmware turbo lock and the 400MHz HWP clamp,
and raises the sustained package power limit (PL1) to 25W.
"""
import glob
import os
import struct
import subprocess
import time

VERSION = "1.1.2"
MSR_MISC_ENABLE = 0x1A0      # bit 38: turbo disabled
MSR_POWER_CTL = 0x1FC        # bit 0: BD PROCHOT enabled
MSR_POWER_UNIT = 0x606       # bits 3:0: power unit, 1/2^n watts
MSR_PKG_POWER_LIMIT = 0x610  # bits 14:0: PL1, bit 63: locked
MSR_HWP_CAP = 0x771          # bits 7:0 highest, 23:16 most efficient ratio
MSR_HWP_REQUEST = 0x774      # bits 7:0 min, 15:8 max, 31:24 energy preference
TURBO_DISABLE = 1 << 38
EPP = 0x40                   # favour higher sustained clocks
PL1_WATTS = 25
MAX_RESETS = 5

CPU_DEV = "/dev/cpu"
PSTATE = "/sys/devices/system/cpu/intel_pstate/status"
CPUINFO_MAX = "/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq"

_last = {}


def log(key, msg):
    """Print a message only when it changes, so the journal stays readable."""
    if _last.get(key) != msg:
        _last[key] = msg
        print(msg, flush=True)


def cpus():
    return sorted(int(os.path.basename(p)) for p in glob.glob(f"{CPU_DEV}/[0-9]*"))


def read_msr(cpu, reg):
    fd = os.open(f"{CPU_DEV}/{cpu}/msr", os.O_RDONLY)
    try:
        return struct.unpack("<Q", os.pread(fd, 8, reg))[0]
    finally:
        os.close(fd)


def write_msr(cpu, reg, val):
    fd = os.open(f"{CPU_DEV}/{cpu}/msr", os.O_WRONLY)
    try:
        os.pwrite(fd, struct.pack("<Q", val), reg)
    finally:
        os.close(fd)


def read_text(path):
    with open(path) as f:
        return f.read().strip()


def write_text(path, val):
    with open(path, "w") as f:
        f.write(val)


def reset_pstate():
    """The kernel only checks the turbo lock when its driver loads, so reload it."""
    if read_text(PSTATE) == "active":
        write_text(PSTATE, "passive")
    write_text(PSTATE, "active")


def unlock(cpu):
    misc = read_msr(cpu, MSR_MISC_ENABLE)
    if misc & TURBO_DISABLE:
        write_msr(cpu, MSR_MISC_ENABLE, misc & ~TURBO_DISABLE)
    pctl = read_msr(cpu, MSR_POWER_CTL)
    if pctl & 1:
        write_msr(cpu, MSR_POWER_CTL, pctl & ~1)
    return bool(misc & TURBO_DISABLE)


def raise_hwp(cpu):
    cap = read_msr(cpu, MSR_HWP_CAP)
    top = cap & 0xFF
    if top <= 8:
        return
    req = read_msr(cpu, MSR_HWP_REQUEST)
    if ((req >> 8) & 0xFF) < top:
        low = max((cap >> 16) & 0xFF, 8)
        write_msr(cpu, MSR_HWP_REQUEST, (EPP << 24) | (top << 8) | low)


def raise_pl1(cpu):
    cur = read_msr(cpu, MSR_PKG_POWER_LIMIT)
    want = PL1_WATTS << (read_msr(cpu, MSR_POWER_UNIT) & 0xF)
    if not cur >> 63 and (cur & 0x7FFF) < want:
        write_msr(cpu, MSR_PKG_POWER_LIMIT, (cur & ~0x7FFF) | want)


def step(state):
    ids = cpus()
    if not ids:
        raise RuntimeError("no MSR devices found, is the msr module loaded?")
    relocked = any([unlock(c) for c in ids])
    top_khz = (read_msr(ids[0], MSR_HWP_CAP) & 0xFF) * 100000
    capped = int(read_text(CPUINFO_MAX)) < top_khz * 0.9
    if not capped:
        state["resets"] = 0
    elif state["resets"] < MAX_RESETS:
        state["resets"] += 1
        reset_pstate()
    for c in ids:
        raise_hwp(c)
    raise_pl1(ids[0])
    now = int(read_text(CPUINFO_MAX)) // 1000
    log("state", f"Turbo lock {'was set, cleared' if relocked else 'clear'}. Kernel speed limit: {now}MHz.")


def main():
    subprocess.run(["/sbin/modprobe", "msr"], check=False)
    subprocess.run(["systemctl", "stop", "thermald"], check=False)
    print(f"DrunkNseriouS' Dell Throttlestopper v{VERSION} started.", flush=True)
    state = {"resets": 0}
    while True:
        try:
            step(state)
            _last.pop("error", None)
        except PermissionError as e:
            log("error", f"ERROR: blocked ({e}). Is Secure Boot on?")
        except Exception as e:
            log("error", f"ERROR: {type(e).__name__}: {e}")
        time.sleep(1.0)


if __name__ == "__main__":
    main()
