#!/usr/bin/env python3
"""
DrunkNseriouS' Dell Throttlestopper (v1.1.3)
By DrunkNseriouS

1. 400MHz fix: clears false BD PROCHOT, the firmware turbo lock and the HWP clamp.
2. DrunkNseriouS' permanent boost: raises the sustained power limit (PL1) from
   15W to 25W and favours higher clocks. This lifts the speed the CPU holds under
   constant load, after short turbo bursts end. The aim is about +400MHz on an
   i5-10210U. Short turbo bursts (PL2) are left as they are.
"""
import ctypes
import glob
import mmap
import os
import struct
import subprocess
import time

VERSION = "1.1.3"
MSR_MISC_ENABLE = 0x1A0      # bit 38: turbo disabled
MSR_POWER_CTL = 0x1FC        # bit 0: BD PROCHOT enabled
MSR_POWER_UNIT = 0x606       # bits 3:0: power unit, 1/2^n watts
MSR_PKG_POWER_LIMIT = 0x610  # bits 14:0: PL1, bit 63: locked
MSR_HWP_CAP = 0x771          # bits 7:0 highest, 23:16 most efficient ratio
MSR_HWP_REQUEST = 0x774      # bits 7:0 min, 15:8 max, 31:24 energy preference
TURBO_DISABLE = 1 << 38

# --- DrunkNseriouS' permanent boost ------------------------------------------
# Higher sustained (non-turbo) clocks under constant load, about +400MHz target.
# Checked every second, so the firmware and desktop power profiles cannot undo it.
PL1_WATTS = 25               # sustained power limit, stock is 15W on the i5-10210U
EPP = 0x40                   # 0 = fastest, 255 = most frugal, kernel default is 128
# -----------------------------------------------------------------------------

MCHBAR_PL = 0x59A0           # second copy of the power limits, in chipset memory
MAX_RESETS = 5

HOST_BRIDGE = "/sys/bus/pci/devices/0000:00:00.0/config"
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
    """Full speed range plus the boost's energy preference (EPP)."""
    cap = read_msr(cpu, MSR_HWP_CAP)
    top = cap & 0xFF
    if top <= 8:
        return
    low = max((cap >> 16) & 0xFF, 8)
    want = (EPP << 24) | (top << 8) | low
    if read_msr(cpu, MSR_HWP_REQUEST) != want:
        write_msr(cpu, MSR_HWP_REQUEST, want)


def boosted(cur, want):
    """Return cur with PL1 raised to want, or None if it should be left alone."""
    pl1 = cur & 0x7FFF
    if cur >> 63 or not cur & 0x8000 or not 0 < pl1 < want:
        return None  # locked, switched off, not a real limit, or already high enough
    return (cur & ~0x7FFF) | want


def open_mchbar():
    """Map the chipset copy of the power limits. Returns None if unavailable."""
    try:
        with open(HOST_BRIDGE, "rb") as f:
            f.seek(0x48)
            raw = struct.unpack("<Q", f.read(8))[0]
        if not raw & 1:
            return None
        base = raw & 0x7FFFFF8000
        fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        try:
            page = mmap.mmap(fd, 0x1000, offset=base + (MCHBAR_PL & ~0xFFF))
        finally:
            os.close(fd)
        return (ctypes.c_uint32 * 2).from_buffer(page, MCHBAR_PL & 0xFFF)
    except Exception as e:
        log("mchbar", f"Chipset power limit not reachable ({e}). Using the CPU limit only.")
        return None


def raise_pl1(cpu, chipset):
    """Boost: the CPU obeys the lower of its two power limits, so raise both."""
    want = PL1_WATTS << (read_msr(cpu, MSR_POWER_UNIT) & 0xF)
    new = boosted(read_msr(cpu, MSR_PKG_POWER_LIMIT), want)
    if new is not None:
        write_msr(cpu, MSR_PKG_POWER_LIMIT, new)
    if chipset is not None:
        cur = chipset[0] | (chipset[1] << 32)
        if boosted(cur, want) is not None:
            chipset[0] = boosted(cur, want) & 0xFFFFFFFF
    unit = 1 << (read_msr(cpu, MSR_POWER_UNIT) & 0xF)
    cpu_w = (read_msr(cpu, MSR_PKG_POWER_LIMIT) & 0x7FFF) / unit
    chip_w = f"{(chipset[0] & 0x7FFF) / unit:g}W" if chipset is not None else "n/a"
    log("boost", f"Boost: sustained power limit {cpu_w:g}W (chipset copy: {chip_w}).")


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
    raise_pl1(ids[0], state.get("chipset"))
    now = int(read_text(CPUINFO_MAX)) // 1000
    log("state", f"Turbo lock {'was set, cleared' if relocked else 'clear'}. Kernel speed limit: {now}MHz.")


def main():
    subprocess.run(["/sbin/modprobe", "msr"], check=False)
    subprocess.run(["systemctl", "stop", "thermald"], check=False)
    print(f"DrunkNseriouS' Dell Throttlestopper v{VERSION} started.", flush=True)
    state = {"resets": 0, "chipset": open_mchbar()}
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
