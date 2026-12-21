# SPDX-License-Identifier: MIT
"""Performance profile of the Pionix Desktop ("modo leve" / "modo completo").

The profile is decided from the real hardware, so the same image behaves well
on a Raspberry Pi 3 B+ (1 GB of RAM, VideoCore IV) and on a Raspberry Pi 4
(1-8 GB of RAM, VideoCore VI):

  light  RAM <= 1.5 GB (Pi 3 B+, Pi 4 1 GB): short fades instead of full
         animations, no window shadows, opaque panel/menus, browser memory
         saver, YouTube limited to 480p
  full   more RAM and a working GPU driver (vc4/v3d): every effect
  no GPU (pixman software rendering, e.g. a failed driver): animations off,
         because every animated frame would be drawn by the CPU

Each effect can be forced in Configurações > Personalização ("auto" follows
this profile). The browser reads the same profile.
"""

import os

from . import util

LIGHT_RAM_MIB = 1536


def mem_total_mib():
    for line in util.read_text("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            try:
                return int(line.split()[1]) // 1024
            except ValueError:
                break
    return 1024


def gpu_driver():
    """'v3d' (Pi 4), 'vc4' (Pi 3 / Pi 4 display) or None."""
    found = None
    try:
        names = sorted(os.listdir("/sys/class/drm"))
    except OSError:
        return None
    for n in names:
        link = f"/sys/class/drm/{n}/device/driver"
        if n.startswith("card") and "-" not in n and os.path.exists(link):
            drv = os.path.basename(os.path.realpath(link))
            if drv.startswith("v3d"):
                return "v3d"
            if drv.startswith("vc4"):
                found = "vc4"
    return found


def software_rendering():
    """True when the compositor draws with the CPU (pixman)."""
    if os.environ.get("WLR_RENDERER") == "pixman":
        return True
    return gpu_driver() is None


def is_light(s=None):
    mode = (s or {}).get("effects", {}).get("profile", "auto") if s else "auto"
    if mode in ("light", "full"):
        return mode == "light"
    return mem_total_mib() <= LIGHT_RAM_MIB


def effects(s):
    """Resolved effects: {'animations': full|lite|off, 'shadows': bool,
    'transparency': bool, 'light': bool, 'reason': str}."""
    e = (s or {}).get("effects", {})
    light = is_light(s)
    soft = software_rendering()
    args = {"m": mem_total_mib(), "g": gpu_driver() or "?"}
    if soft:
        auto_anim, tmpl = "off", "sem aceleração gráfica (renderização por software)"
    elif light:
        auto_anim, tmpl = "lite", "{m} MB de RAM"
    else:
        auto_anim, tmpl = "full", "GPU {g}, {m} MB de RAM"
    reason = tmpl.format(**args)
    anim = e.get("animations", "auto")
    if anim not in ("full", "lite", "off"):
        anim = auto_anim
    sh = e.get("shadows", "auto")
    shadows = (not light and not soft) if sh not in ("on", "off") else sh == "on"
    tr = e.get("transparency", "auto")
    transparency = (not light and not soft) if tr not in ("on", "off") else tr == "on"
    return {"animations": anim, "shadows": shadows, "transparency": transparency,
            "light": light, "software": soft, "reason": reason, "reason_tmpl": tmpl, "reason_args": args}
