# DrunkNseriouS' Dell Throttlestopper

By **DrunkNseriouS**

Fixes Dell computers stuck at **400MHz** on Ubuntu and Debian when the firmware cannot identify the power adapter.

## What it fixes

When a Dell cannot read the adapter's ID (broken centre pin, worn DC jack or third-party adapter), the firmware can:

1. Lock **Turbo Boost** off (`MSR 0x1A0`, bit 38)
2. Enable external throttling through **BD PROCHOT** (`MSR 0x1FC`, bit 0)
3. Clamp the processor's speed request to **400MHz** (`MSR 0x774`)

Linux's `intel_pstate` driver only checks the turbo lock when it loads, so clearing the lock is not enough. This tool clears all three, reloads the driver, then checks every second in case the firmware sets them again.

It starts early in boot, so startup does not run at 400MHz.

## DrunkNseriouS' permanent boost

On top of the 400MHz fix, this raises the speed the processor holds under **constant load**, after short turbo bursts end:

- Sustained power limit (PL1) goes from 15W to **25W**
- The processor is told to favour higher clocks (EPP 64 instead of 128)

The aim is about **+400MHz** sustained on an i5-10210U. The gain depends on your processor and cooling. Short turbo bursts (PL2) are left as they are.

It is checked every second, so it stays on. That also means KDE or GNOME power saver modes have less effect.

## Requirements

- Ubuntu, Debian or a derivative with systemd
- An Intel processor that uses `intel_pstate` with hardware P-states (HWP)
- **Secure Boot disabled**, because the kernel blocks these register writes when it is on

Tested on: Dell Inspiron 5490 AIO, Core i5-10210U, Ubuntu 26.04, kernel 7.0.

The 25W limit suits 15W U-series processors that Intel allows to run at 25W. If yours has a different rating, change `PL1_WATTS` in `/usr/bin/dell-throttlestop`.

## Install

Download the `.deb` from [Releases](https://github.com/LordDavidAtkins/drunknserious-dell-throttlestopper/releases), then run this in the same folder:

```bash
sudo apt install ./drunknserious-dell-throttlestopper_v1.1.3.deb
```

Or double-click the file in your file manager and choose **Install**.

It replaces the older `dell-400mhz-fix` package.

## Check it works

```bash
sudo journalctl -u dell-throttlestop -n 6 --no-pager -o cat
watch -n1 'grep MHz /proc/cpuinfo'
```

The log should show a kernel speed limit well above 400MHz.

## Uninstall

```bash
sudo apt remove drunknserious-dell-throttlestopper
```

Reboot to restore the firmware's settings.

## Safety

- **Check your adapter.** This tool ignores Dell's warning that it cannot identify the adapter. Use one that meets the wattage your Dell needs (for example a full 65W or 90W adapter, not a 45W one), or it may shut down under load.
- The processor's own overheat protection stays on.
- `thermald` is kept off while this package is installed.
- Use at your own risk.

## Changes

### 1.1.3
- Fixed a bug that stopped the script changing any settings
- DrunkNseriouS' permanent boost now works and is documented in the script
- Reloads `intel_pstate` so the kernel notices that turbo is unlocked
- Starts early in boot instead of last
- Fixed the installer enabling the wrong service name
- Checks the chipset power limit looks valid before changing it

Version 1.1.0 contains the bug above and should not be used.
