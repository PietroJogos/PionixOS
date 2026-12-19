# SPDX-License-Identifier: MIT
"""ALSA volume control through amixer (alsa-utils)."""

import re

from . import util

PREFERRED = ["Master", "PCM", "Headphone", "HDMI", "Speaker", "Digital", "Playback"]
_VOL = re.compile(r"\[(\d+)%\]")
_SW = re.compile(r"\[(on|off)\]")


def cards():
    """[(index, id, description)] from /proc/asound/cards."""
    out = []
    for line in util.read_text("/proc/asound/cards").splitlines():
        m = re.match(r"\s*(\d+)\s+\[(\S+)\s*\]:\s*(.*)", line)
        if m:
            desc = m.group(3).split(" - ", 1)[-1].strip()
            out.append((int(m.group(1)), m.group(2), desc))
    return out


def card_label(card_id, desc):
    low = (card_id + " " + desc).lower()
    if "hdmi" in low:
        return "HDMI"
    if "headphone" in low or "bcm2835" in low:
        return "Fone de ouvido (P2)" if "head" in low else desc
    return desc or card_id


def controls(card):
    rc, out, _ = util.run(["amixer", "-c", str(card), "scontrols"], timeout=3)
    if rc != 0:
        return []
    return re.findall(r"Simple mixer control '([^']+)',\d+", out)


def control(card):
    ctl = controls(card)
    for p in PREFERRED:
        for c in ctl:
            if c == p:
                return c
    for c in ctl:
        rc, out, _ = util.run(["amixer", "-c", str(card), "sget", c], timeout=3)
        if rc == 0 and "pvolume" in out:
            return c
    return None


def default_card(settings):
    want = int(settings.get("audio", {}).get("card", -1))
    cl = cards()
    if any(c[0] == want for c in cl):
        return want
    return cl[0][0] if cl else None


def get(card):
    """Returns (volume_percent or None, muted bool or None, control name or None)."""
    if card is None:
        return None, None, None
    ctl = control(card)
    if not ctl:
        return None, None, None
    rc, out, _ = util.run(["amixer", "-c", str(card), "sget", ctl], timeout=3)
    if rc != 0:
        return None, None, ctl
    v = _VOL.findall(out)
    s = _SW.findall(out)
    vol = int(v[0]) if v else None
    muted = (s[0] == "off") if s else None
    return vol, muted, ctl


def set_volume(card, percent):
    ctl = control(card) if card is not None else None
    if not ctl:
        return False
    percent = max(0, min(100, int(percent)))
    rc, _, _ = util.run(["amixer", "-q", "-c", str(card), "sset", ctl, f"{percent}%"], timeout=3)
    return rc == 0


def set_muted(card, muted):
    ctl = control(card) if card is not None else None
    if not ctl:
        return False
    rc, _, _ = util.run(["amixer", "-q", "-c", str(card), "sset", ctl,
                         "mute" if muted else "unmute"], timeout=3)
    return rc == 0


def step(card, delta):
    vol, _, _ = get(card)
    if vol is None:
        return None
    set_volume(card, vol + delta)
    return get(card)[0]


def test_sound(card):
    dev = f"plughw:{card}" if card is not None else "default"
    return util.spawn(["timeout", "6", "speaker-test", "-D", dev, "-c", "2", "-t", "sine",
                       "-f", "440", "-l", "1"])
