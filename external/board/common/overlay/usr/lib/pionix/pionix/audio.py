# SPDX-License-Identifier: MIT
"""Sound output of the Pionix Desktop.

Since 0.0.4 the desktop session runs PulseAudio (one small daemon per user,
started by pionix-session). It mixes every program (browser, videos, alerts),
gives each output device a volume and a mute switch -- also the HDMI outputs,
which have no hardware mixer -- picks up USB sound cards when they are plugged
in, and moves the sound that is playing when the user chooses another output.

Outputs on the Raspberry Pi 3 B+ / 4:
  bcm2835 Headphones   3.5 mm jack "P2" (snd_bcm2835, dtparam=audio=on)
  vc4-hdmi(-0/-1)      HDMI (vc4 KMS driver; the Pi 4 has two micro-HDMI ports)
  USB-Audio            USB headsets, speakers and adapters (snd-usb-audio)

Without PulseAudio (text console, daemon not running) the functions fall back
to ALSA through amixer, as in 0.0.3.
"""

import json
import os
import re
import struct
import subprocess
import tempfile
import wave

from . import util

PREFERRED = ["Master", "PCM", "Headphone", "HDMI", "Speaker", "Digital", "Playback"]
_VOL = re.compile(r"\[(\d+)%\]")
_SW = re.compile(r"\[(on|off)\]")


class Output:
    """One playback device."""

    def __init__(self, name, label, kind, volume=None, muted=None, default=False,
                 available=True, detail="", backend="pulse"):
        self.name = name            # PulseAudio sink name, or ALSA card index (str)
        self.label = label          # user-facing name (Portuguese source string)
        self.kind = kind            # analog | hdmi | usb | other
        self.volume = volume        # percent or None
        self.muted = muted
        self.default = default
        self.available = available  # False: e.g. HDMI without a monitor
        self.detail = detail
        self.backend = backend

    def __repr__(self):
        return f"Output({self.name!r}, {self.label!r}, {self.kind}, vol={self.volume}, muted={self.muted})"


# ------------------------------------------------------------------ naming
def _kind_and_label(card_name, desc, bus, product):
    low = f"{card_name} {desc}".lower()
    if bus == "usb" or "usb" in low:
        name = product or desc or card_name or "USB"
        return "usb", f"{name} (USB)"
    if "hdmi" in low:
        m = re.search(r"hdmi[-_ ]?(\d)", card_name.lower())
        if m:
            return "hdmi", f"HDMI {int(m.group(1)) + 1}"
        return "hdmi", "HDMI"
    if "headphone" in low or "bcm2835" in low:
        return "analog", "Fone de ouvido (P2, 3,5 mm)"
    return "other", desc or card_name or "?"


def card_label(card_id, desc):
    """Label of an ALSA card (kept for the ALSA fallback and diagnostics)."""
    return _kind_and_label(card_id, desc, "", "")[1]


# ------------------------------------------------------------------ PulseAudio
def _pactl(*args, timeout=4):
    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    try:
        p = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def pulse_running():
    rc, _out = _pactl("info", timeout=3)
    return rc == 0


def _percent(vol):
    vals = []
    for ch in (vol or {}).values():
        try:
            vals.append(int(str(ch.get("value_percent", "0")).rstrip("%")))
        except (ValueError, AttributeError):
            pass
    return round(sum(vals) / len(vals)) if vals else None


def _pulse_outputs():
    rc, out = _pactl("-f", "json", "list", "sinks")
    if rc != 0:
        return None
    try:
        sinks = json.loads(out)
    except ValueError:
        return None
    _rc, dflt = _pactl("get-default-sink")
    dflt = dflt.strip()
    res = []
    for s in sinks:
        props = s.get("properties", {}) or {}
        if props.get("device.class") == "monitor" or s.get("name", "").endswith(".monitor"):
            continue
        if s.get("name") == "auto_null":
            continue
        kind, label = _kind_and_label(props.get("alsa.card_name", ""), s.get("description", ""),
                                      props.get("device.bus", ""), props.get("device.product.name", ""))
        ports = s.get("ports") or []
        active = s.get("active_port")
        avail = True
        for p in ports:
            if p.get("name") == active and p.get("availability") == "not available":
                avail = False
        detail = " · ".join(x for x in (props.get("alsa.card_name"), s.get("description")) if x)
        res.append(Output(s.get("name"), label, kind, _percent(s.get("volume")), bool(s.get("mute")),
                          s.get("name") == dflt, avail, detail))
    # two outputs with the same label (e.g. two identical USB adapters)
    seen = {}
    for o in res:
        seen[o.label] = seen.get(o.label, 0) + 1
    for o in res:
        if seen[o.label] > 1:
            o.label = f"{o.label} [{o.name.split('.')[-2] if o.name.count('.') > 1 else o.name}]"
    return res


# ------------------------------------------------------------------ ALSA fallback
def cards():
    """[(index, id, description)] from /proc/asound/cards."""
    out = []
    for line in util.read_text("/proc/asound/cards").splitlines():
        m = re.match(r"\s*(\d+)\s+\[(\S+)\s*\]:\s*(.*)", line)
        if m:
            desc = m.group(3).split(" - ", 1)[-1].strip()
            out.append((int(m.group(1)), m.group(2), desc))
    return out


def _controls(card):
    rc, out, _ = util.run(["amixer", "-c", str(card), "scontrols"], timeout=3)
    if rc != 0:
        return []
    return re.findall(r"Simple mixer control '([^']+)',\d+", out)


def _control(card):
    ctl = _controls(card)
    for p in PREFERRED:
        if p in ctl:
            return p
    for c in ctl:
        rc, out, _ = util.run(["amixer", "-c", str(card), "sget", c], timeout=3)
        if rc == 0 and "pvolume" in out:
            return c
    return None


def _alsa_get(card):
    ctl = _control(card)
    if not ctl:
        return None, None
    rc, out, _ = util.run(["amixer", "-c", str(card), "sget", ctl], timeout=3)
    if rc != 0:
        return None, None
    v, s = _VOL.findall(out), _SW.findall(out)
    return (int(v[0]) if v else None), ((s[0] == "off") if s else None)


def _alsa_default_card():
    from . import config
    want = int(config.load().get("audio", {}).get("card", -1))
    cl = cards()
    if any(c[0] == want for c in cl):
        return want
    return cl[0][0] if cl else None


def _alsa_outputs():
    cur = _alsa_default_card()
    res = []
    for idx, cid, desc in cards():
        kind, label = _kind_and_label(cid, desc, "usb" if "usb" in desc.lower() else "", desc)
        vol, muted = _alsa_get(idx)
        res.append(Output(str(idx), label, kind, vol, muted, idx == cur, True, f"{cid} · {desc}", "alsa"))
    return res


# ------------------------------------------------------------------ public API
def backend():
    return "pulse" if pulse_running() else ("alsa" if cards() else None)


def outputs():
    """All playback devices, the default one marked."""
    res = _pulse_outputs()
    if res is None:
        return _alsa_outputs()
    return res


def default_output(outs=None):
    outs = outputs() if outs is None else outs
    for o in outs:
        if o.default:
            return o
    return outs[0] if outs else None


def get():
    """(volume percent or None, muted or None, Output or None) of the default output."""
    o = default_output()
    if o is None:
        return None, None, None
    return o.volume, o.muted, o


def set_default(name):
    """Choose the output; sound that is already playing moves to it."""
    o = next((x for x in outputs() if x.name == name), None)
    if o is None:
        return False
    if o.backend == "pulse":
        rc, _ = _pactl("set-default-sink", name)
        if rc != 0:
            return False
        # move streams that were explicitly bound to another output too
        rc2, out = _pactl("-f", "json", "list", "sink-inputs")
        try:
            for si in json.loads(out) if rc2 == 0 else []:
                _pactl("move-sink-input", str(si.get("index")), name)
        except ValueError:
            pass
        return True
    from . import config
    s = config.load()
    s.setdefault("audio", {})["card"] = int(name)
    config.save(s)
    return True


def set_volume(percent, name=None):
    percent = max(0, min(150, int(percent)))
    o = default_output() if name is None else next((x for x in outputs() if x.name == name), None)
    if o is None:
        return False
    if o.backend == "pulse":
        return _pactl("set-sink-volume", o.name, f"{percent}%")[0] == 0
    ctl = _control(o.name)
    return bool(ctl) and util.run(["amixer", "-q", "-c", o.name, "sset", ctl, f"{min(percent, 100)}%"],
                                  timeout=3)[0] == 0


def set_muted(muted, name=None):
    o = default_output() if name is None else next((x for x in outputs() if x.name == name), None)
    if o is None:
        return False
    if o.backend == "pulse":
        return _pactl("set-sink-mute", o.name, "1" if muted else "0")[0] == 0
    ctl = _control(o.name)
    return bool(ctl) and util.run(["amixer", "-q", "-c", o.name, "sset", ctl,
                                   "mute" if muted else "unmute"], timeout=3)[0] == 0


def toggle_mute():
    vol, muted, o = get()
    if o is None:
        return None
    set_muted(not muted)
    return not muted


def step(delta):
    vol, muted, o = get()
    if vol is None:
        return None
    if muted and delta > 0:
        set_muted(False)
    set_volume(min(100, max(0, vol + delta)) if vol <= 100 else vol + delta)
    return get()[0]


def _test_wav():
    """A 0.8 s two-tone chime (generated, 48 kHz stereo 16-bit)."""
    path = os.path.join(tempfile.gettempdir(), f"pionix-test-sound-{os.getuid()}.wav")
    if os.path.exists(path):
        return path
    import math
    rate, frames = 48000, []
    for i in range(int(rate * 0.8)):
        t = i / rate
        f = 660.0 if t < 0.4 else 880.0
        env = min(1.0, t * 40) * min(1.0, (0.8 - t) * 8) * (1.0 if t < 0.4 else 0.85)
        v = int(9000 * env * math.sin(2 * math.pi * f * t))
        frames.append(struct.pack("<hh", v, v))
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(frames))
    return path


def test_sound(name=None):
    """Play a short chime on the chosen (or default) output."""
    o = default_output() if name is None else next((x for x in outputs() if x.name == name), None)
    path = _test_wav()
    if o is not None and o.backend == "pulse":
        return util.spawn(["paplay", f"--device={o.name}", path])
    dev = f"plughw:{o.name}" if o is not None else "default"
    return util.spawn(["timeout", "6", "aplay", "-q", "-D", dev, path])
