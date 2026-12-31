# DrunkNseriouS' Dell Throttlestopper for Ubuntu / Debian

## Why This Happens
When the center ID pin on a Dell power adapter or DC jack breaks, Dell's motherboard firmware cannot verify the charger's wattage and locks the CPU to **400MHz** using three hardware flags:
1. Sets **BD PROCHOT** (`MSR 0x1FC`, bit 0)
2. Disables **Intel Turbo Boost** (`MSR 0x1A0`, bit 38)
3. Clamps **Hardware P-States (HWP)** (`MSR 0x774`) to `400MHz` while `intel_pstate` enforces the BIOS `_PPC` limit.

**DrunkNseriouS' Dell Throttlestopper** installs a lightweight background service (`dell-throttlestop`) that mimics **ThrottleStop** on Windows—automatically unlocking BD PROCHOT, Turbo Boost, and autonomous HWP scaling across all cores, and lifting the sustained power budget (`PL1`) to **25W** for higher sustained clocks on boot and wake from sleep.

## Prerequisites
* **Ubuntu / Debian** (or Linux Mint, Pop!_OS, etc.) on an Intel Core CPU (6th Gen–13th Gen+)
* **Secure Boot must be Disabled in BIOS** (Linux kernel lockdown blocks direct MSR register writes when Secure Boot is active).
* **Adequate Power Supply:** Ensure you are using your system's full-wattage adapter (e.g., 65W or 90W) rather than an undersized 45W charger.

## How to Install
**Option A (Terminal):**
```bash
sudo apt install ./drunknserious-dell-throttlestopper_1.1.0_all.deb
```

**Option B (GUI):**
Double-click `drunknserious-dell-throttlestopper_1.1.0_all.deb` in your file manager and click **Install**.

### Verify It Works
Check your live CPU speeds:
```bash
watch -n 1 "grep MHz /proc/cpuinfo"
```

## How to Uninstall
```bash
sudo apt remove drunknserious-dell-throttlestopper
```

## Safety Note
This package only clears the *external* false BD PROCHOT signal caused by the charger ID pin. Your CPU's internal `PROCHOT` thermal protection remains active and will still throttle or shut down the processor if it approaches critical temperatures (~100°C).
