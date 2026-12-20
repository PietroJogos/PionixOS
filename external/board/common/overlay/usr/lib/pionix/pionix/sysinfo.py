# SPDX-License-Identifier: MIT
"""Real hardware/system information read from /proc and /sys."""

import glob
import os
import platform
import time

from . import release_info, util


def board_model():
    m = util.read_text("/proc/device-tree/model").rstrip("\x00").strip()
    if m:
        return m
    for line in util.read_text("/proc/cpuinfo").splitlines():
        if line.startswith("Model"):
            return line.split(":", 1)[1].strip()
    return platform.machine()


def cpu_info():
    text = util.read_text("/proc/cpuinfo")
    cores = text.count("processor\t:") or os.cpu_count() or 1
    part = ""
    for line in text.splitlines():
        if line.startswith("CPU part"):
            part = line.split(":", 1)[1].strip()
            break
    names = {"0xd03": "ARM Cortex-A53", "0xd08": "ARM Cortex-A72", "0xd0b": "ARM Cortex-A76",
             "0xd07": "ARM Cortex-A57", "0xd05": "ARM Cortex-A55"}
    name = names.get(part.lower(), f"ARM ({part})" if part else platform.processor() or "CPU")
    base = "/sys/devices/system/cpu/cpu0/cpufreq"
    cur = util.read_first(f"{base}/scaling_cur_freq")
    mx = util.read_first(f"{base}/cpuinfo_max_freq")
    gov = util.read_first(f"{base}/scaling_governor")
    govs = util.read_first(f"{base}/scaling_available_governors").split()
    return {
        "name": name,
        "cores": cores,
        "arch": platform.machine(),
        "cur_mhz": int(cur) // 1000 if cur.isdigit() else None,
        "max_mhz": int(mx) // 1000 if mx.isdigit() else None,
        "governor": gov or None,
        "governors": govs,
    }


def cpu_times():
    line = util.read_text("/proc/stat").splitlines()[0].split()[1:]
    vals = [int(v) for v in line]
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return sum(vals), idle


def cpu_usage(prev):
    """prev = (total, idle) from cpu_times(); returns (percent, new_prev)."""
    now = cpu_times()
    if not prev:
        return 0.0, now
    dt = now[0] - prev[0]
    di = now[1] - prev[1]
    return (100.0 * (dt - di) / dt if dt > 0 else 0.0), now


def memory():
    info = {}
    for line in util.read_text("/proc/meminfo").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            info[parts[0].rstrip(":")] = int(parts[1]) * 1024
    total = info.get("MemTotal", 0)
    avail = info.get("MemAvailable", info.get("MemFree", 0))
    return {"total": total, "available": avail, "used": max(0, total - avail),
            "swap_total": info.get("SwapTotal", 0), "swap_free": info.get("SwapFree", 0)}


def storage(path="/"):
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    return {"path": path, "total": total, "free": free, "used": total - st.f_bfree * st.f_frsize}


def root_disk():
    """Name of the disk that holds / (mmcblk0 for a microSD, sda for a USB
    boot on the Pi 4, vda under QEMU), or None."""
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 4 and parts[4] == "/":
                    real = os.path.realpath(f"/sys/dev/block/{parts[2]}")
                    if os.path.exists(os.path.join(real, "partition")):
                        real = os.path.dirname(real)
                    name = os.path.basename(real)
                    return name if os.path.exists(f"/sys/block/{name}") else None
    except OSError:
        pass
    return None


def sd_card_size():
    for dev in (root_disk(), "mmcblk0", "vda", "sda"):
        s = util.read_first(f"/sys/block/{dev}/size") if dev else ""
        if s.isdigit():
            return dev, int(s) * 512
    return None, None


def temperature():
    """CPU/SoC temperature in degrees C, or None."""
    for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        t = util.read_first(f"{zone}/temp")
        if t.lstrip("-").isdigit():
            return int(t) / 1000.0
    return None


def is_pi4():
    return board_model().startswith(("Raspberry Pi 4", "Raspberry Pi 400", "Raspberry Pi Compute Module 4"))


def psu_text():
    """Recommended power supply of this board (untranslated pt-BR source text)."""
    return "5,1 V / 3 A (USB-C)" if is_pi4() else "5,1 V / 2,5 A (micro-USB)"


def undervoltage():
    """True/False from the Raspberry Pi firmware hwmon (rpi_volt), None if unknown."""
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        if util.read_first(f"{hw}/name") == "rpi_volt":
            v = util.read_first(f"{hw}/in0_lcrit_alarm")
            return v == "1" if v else None
    return None


def uptime_seconds():
    try:
        return float(util.read_text("/proc/uptime").split()[0])
    except (IndexError, ValueError):
        return 0.0


def format_uptime(sec, _=lambda s: s):
    sec = int(sec)
    d, sec = divmod(sec, 86400)
    h, sec = divmod(sec, 3600)
    m = sec // 60
    if d:
        return _("{d} d {h} h {m} min").format(d=d, h=h, m=m)
    if h:
        return _("{h} h {m} min").format(h=h, m=m)
    return _("{m} min").format(m=m)


def os_info():
    r = release_info()
    return {
        "name": r.get("PIONIX_NAME", "Pionix OS"),
        "version": r.get("PIONIX_VERSION", "?"),
        "stage": r.get("PIONIX_STAGE", "Alpha"),
        "arch": r.get("PIONIX_ARCH", "ARM64"),
        "build": r.get("PIONIX_BUILD_DATE", ""),
        "buildroot": r.get("PIONIX_BUILDROOT", ""),
        "kernel": platform.release(),
        "hostname": platform.node(),
    }


def usb_devices():
    devs = []
    for d in sorted(glob.glob("/sys/bus/usb/devices/*")):
        base = os.path.basename(d)
        if ":" in base:
            continue
        vid = util.read_first(f"{d}/idVendor")
        pid = util.read_first(f"{d}/idProduct")
        if not vid:
            continue
        prod = util.read_first(f"{d}/product")
        manu = util.read_first(f"{d}/manufacturer")
        cls = util.read_first(f"{d}/bDeviceClass")
        speed = util.read_first(f"{d}/speed")
        ifaces = []
        for i in glob.glob(f"{d}/{base}:*"):
            ic = util.read_first(f"{i}/bInterfaceClass")
            ip = util.read_first(f"{i}/bInterfaceProtocol")
            ifaces.append((ic, ip))
        devs.append({"bus": base, "vendor": vid, "product_id": pid, "product": prod,
                     "manufacturer": manu, "class": cls, "speed": speed,
                     "interfaces": ifaces, "hub": cls == "09"})
    return devs


def usb_kind(dev):
    """Rough device type from interface classes."""
    for ic, ip in dev.get("interfaces", []):
        if ic == "03":
            return {"01": "keyboard", "02": "mouse"}.get(ip, "hid")
        if ic == "08":
            return "storage"
        if ic == "01":
            return "audio"
        if ic in ("02", "0a"):
            return "network"
        if ic == "e0":
            return "bluetooth"
    if dev.get("hub"):
        return "hub"
    return "other"


def input_devices():
    """Keyboards and pointers from /proc/bus/input/devices."""
    out = []
    block = {}
    for line in util.read_text("/proc/bus/input/devices").splitlines() + [""]:
        if not line.strip():
            if block:
                h = block.get("H", "")
                kind = None
                if "kbd" in h and "EV=120013" in block.get("B", ""):
                    kind = "keyboard"
                if "mouse" in h:
                    kind = "pointer"
                if kind:
                    out.append({"name": block.get("N", "").replace('Name="', "").rstrip('"'),
                                "kind": kind})
            block = {}
            continue
        if len(line) > 2 and line[1] == ":":
            key = line[0]
            val = line[3:]
            if key == "B" and val.startswith("EV="):
                block["B"] = val
            elif key not in block:
                block[key] = val
    return out


def now_local():
    return time.localtime()
