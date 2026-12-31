#!/usr/bin/env python3
"""
DrunkNseriouS' Dell Throttlestopper (v1.1.0)
Fixes false BD PROCHOT, BIOS Turbo Disable, HWP clamping, and lifts PL1 to 25W.
"""
import mmap
import os
import struct
import subprocess
import time

MSR_MISC_ENABLE     = 0x1A0   # Bit 38: Turbo Mode Disable
MSR_POWER_CTL       = 0x1FC   # Bit 0: BD PROCHOT
MSR_PKG_POWER_LIMIT = 0x610   # Package Power Limits (PL1 / PL2)
MSR_HWP_CAP         = 0x771   # HWP Hardware Capabilities
MSR_HWP_REQUEST     = 0x774   # HWP Request Register
EPP_PERFORMANCE     = 0x40    # 64 = Favor higher sustained clocks under load

# 25W PL1 (0xC8 = 200 * 1/8W) / 51W PL2 (0x198 = 408 * 1/8W) with standard time windows
TARGET_POWER_LIMIT  = 0x00DD819800DC80C8

def get_mchbar_mmap():
    try:
        with open("/sys/bus/pci/devices/0000:00:00.0/config", "rb") as f:
            f.seek(0x48)
            mchbar = struct.unpack("<Q", f.read(8))[0] & 0x7FFFFF8000
        fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        return mmap.mmap(fd, 0x6000, offset=mchbar)
    except Exception:
        return None

def read_msr(cpu, reg):
    with open(f"/dev/cpu/{cpu}/msr", "rb") as f:
        os.lseek(f, reg, os.SEEK_SET)
        return struct.unpack("<Q", f.read(8))[0]

def write_msr(cpu, reg, val):
    with open(f"/dev/cpu/{cpu}/msr", "wb") as f:
        os.lseek(f, reg, os.SEEK_SET)
        f.write(struct.pack("<Q", val))

def set_pstate_passive():
    status_path = "/sys/devices/system/cpu/intel_pstate/status"
    try:
        with open(status_path, "r") as f:
            if f.read().strip() != "passive":
                with open(status_path, "w") as fw:
                    fw.write("passive")
    except Exception:
        pass

def get_hwp_target(cpu=0):
    try:
        cap = read_msr(cpu, MSR_HWP_CAP)
        max_ratio = cap & 0xFF
        min_ratio = max((cap >> 16) & 0xFF, 0x08)
        if max_ratio > 0x08:
            return (EPP_PERFORMANCE << 24) | (0x00 << 16) | (max_ratio << 8) | min_ratio
    except Exception:
        pass
    return 0x40002A08

def main():
    subprocess.run(["/sbin/modprobe", "msr"], check=False)
    subprocess.run(["systemctl", "stop", "thermald"], check=False)
    num_cpus = os.cpu_count() or 1
    hwp_target = get_hwp_target(0)
    mmio = get_mchbar_mmap()

    print(f"DrunkNseriouS' Dell Throttlestopper v1.1.0 active (HWP: {hex(hwp_target)}, PL1: 25W).", flush=True)
    while True:
        try:
            set_pstate_passive()
            for cpu in range(num_cpus):
                misc = read_msr(cpu, MSR_MISC_ENABLE)
                if misc & (1 << 38):
                    write_msr(cpu, MSR_MISC_ENABLE, misc & ~(1 << 38))

                pctl = read_msr(cpu, MSR_POWER_CTL)
                if pctl & 1:
                    write_msr(cpu, MSR_POWER_CTL, pctl & ~1)

                hwp = read_msr(cpu, MSR_HWP_REQUEST)
                if hwp != hwp_target:
                    write_msr(cpu, MSR_HWP_REQUEST, hwp_target)

            pwr = read_msr(0, MSR_PKG_POWER_LIMIT)
            if not (pwr & (1 << 63)) and (pwr & 0x7FFF) < 0xC8:
                write_msr(0, MSR_PKG_POWER_LIMIT, TARGET_POWER_LIMIT)

            if mmio is not None:
                mmio_pwr = struct.unpack("<Q", mmio[0x59A0:0x59A8])[0]
                if not (mmio_pwr & (1 << 63)) and (mmio_pwr & 0x7FFF) < 0xC8:
                    mmio[0x59A0:0x59A8] = struct.pack("<Q", TARGET_POWER_LIMIT)

        except PermissionError:
            print("ERROR: Permission denied writing MSR. Disable Secure Boot in BIOS.", flush=True)
            time.sleep(10.0)
        except Exception as e:
            print(f"Warning: {e}", flush=True)

        time.sleep(1.0)

if __name__ == "__main__":
    main()
