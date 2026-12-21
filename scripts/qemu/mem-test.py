#!/usr/bin/env python3
"""Pionix OS - RAM measurement of a Pionix image in QEMU (machine "virt").

Usage: mem-test.py <PionixOS-...img> <virt-kernel-Image> <log-prefix> [RAM, e.g. 1G]

Boots the image's root filesystem unchanged (on a temporary copy) with the same
QEMU setup as gui-test.py and records real numbers from the guest kernel:

  idle            desktop up, nothing opened, 90 s after the shell is ready
  browser-page    Pionix Browser showing https://example.com
  browser-youtube Pionix Browser playing a YouTube video (real site, 150 s).
                  Playback is confirmed by the guest's (emulated USB) sound
                  card being in the RUNNING state; if the video did not start
                  by itself, the test clicks the player once.
  after-close     60 s after the browser was closed (are resources released?)

For each point: /proc/meminfo ("used" = MemTotal - MemAvailable), zram usage
and, per process, RSS / PSS / swapped memory from /proc/<pid>/smaps_rollup.
PSS (proportional set size) splits shared libraries between the processes that
use them, so the PSS column adds up to the real total, unlike RSS.

Limits: QEMU's CPU is emulated (slow), there is no VideoCore GPU (software
rendering, no hardware video decoding) and RAM sizes/kernel reservations differ
from a real Raspberry Pi. The numbers compare versions under identical
conditions; they are not the numbers of a physical Pi.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

_spec = importlib.util.spec_from_file_location("guitest", os.path.join(os.path.dirname(__file__), "gui-test.py"))
gt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gt)

YOUTUBE = os.environ.get("PIONIX_MEMTEST_VIDEO", "https://www.youtube.com/watch?v=aqz-KE-bpKQ")

SNAP = r"""import json, os, sys
def meminfo():
    d = {}
    for l in open('/proc/meminfo'):
        k, v = l.split(':', 1)
        d[k] = int(v.split()[0])
    return d
procs = []
for p in os.listdir('/proc'):
    if not p.isdigit():
        continue
    try:
        cmd = open('/proc/%s/cmdline' % p, 'rb').read().replace(b'\0', b' ').decode('utf-8', 'replace').strip()
        if not cmd:
            continue  # kernel thread
        comm = open('/proc/%s/comm' % p).read().strip()
        user = None
        for l in open('/proc/%s/status' % p):
            if l.startswith('Uid:'):
                user = int(l.split()[1])
        r = {}
        for l in open('/proc/%s/smaps_rollup' % p):
            f = l.split()
            if len(f) >= 2 and f[0] in ('Rss:', 'Pss:', 'Swap:', 'SwapPss:'):
                r[f[0][:-1].lower()] = int(f[1])
        procs.append(dict(pid=int(p), uid=user, comm=comm, cmd=cmd[:120], **r))
    except (OSError, ValueError):
        pass
m = meminfo()
zram = {}
try:
    f = open('/sys/block/zram0/mm_stat').read().split()
    zram = dict(orig_kb=int(f[0]) // 1024, compr_kb=int(f[1]) // 1024, used_kb=int(f[2]) // 1024)
except OSError:
    pass
up = float(open('/proc/uptime').read().split()[0])
print(json.dumps(dict(label=sys.argv[1], uptime=up, used_kb=m['MemTotal'] - m['MemAvailable'], meminfo=m,
                      zram=zram, procs=procs)))
"""


def summarize(snap):
    m = snap["meminfo"]
    lines = [f"== {snap['label']} (uptime {snap['uptime']:.0f} s)",
             f"MemTotal {m['MemTotal'] // 1024} MiB | used (Total-Available) {snap['used_kb'] // 1024} MiB | "
             f"MemFree {m['MemFree'] // 1024} MiB | Cached {m['Cached'] // 1024} MiB | Shmem {m['Shmem'] // 1024} MiB | "
             f"Swap used {(m['SwapTotal'] - m['SwapFree']) // 1024} MiB of {m['SwapTotal'] // 1024} MiB",
             f"zram: {snap['zram']}"]
    procs = sorted(snap["procs"], key=lambda p: -(p.get("pss", 0) + p.get("swappss", 0)))
    tot = sum(p.get("pss", 0) for p in procs)
    lines.append(f"processes: {len(procs)} | sum of PSS {tot // 1024} MiB")
    lines.append(f"{'PID':>6} {'UID':>5} {'PSS kB':>8} {'RSS kB':>8} {'SWAP kB':>8}  COMMAND")
    for p in procs:
        lines.append(f"{p['pid']:>6} {p['uid']:>5} {p.get('pss', 0):>8} {p.get('rss', 0):>8} {p.get('swap', 0):>8}  {p['cmd']}")
    return "\n".join(lines)


def main():
    img_src, kernel, prefix = sys.argv[1], sys.argv[2], sys.argv[3]
    ram = sys.argv[4] if len(sys.argv) > 4 else "1G"
    os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
    work = tempfile.mkdtemp(prefix="pionix-mem-")
    proc = None
    snaps = []
    try:
        img = os.path.join(work, "sd.img")
        shutil.copyfile(img_src, img)
        qmp_path = os.path.join(work, "qmp.sock")
        cmd = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", ram,
               "-accel", "tcg,thread=multi", "-kernel", kernel,
               "-append", "root=/dev/vda2 rootfstype=ext4 rootwait console=ttyAMA0 console=tty1",
               "-drive", f"file={img},if=none,format=raw,id=hd", "-device", "virtio-blk-pci,drive=hd",
               "-device", f"virtio-gpu-pci,xres={gt.W},yres={gt.H}",
               "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci",
               "-netdev", "user,id=n0", "-device", "virtio-net-pci,netdev=n0",
               # a sound card, so that video playback can be confirmed (sound
               # output RUNNING); the audio itself is discarded
               "-device", "qemu-xhci,id=xhci", "-audiodev", "none,id=snd0",
               "-device", "usb-audio,audiodev=snd0,bus=xhci.0",
               "-chardev", "stdio,id=ser0,signal=off", "-serial", "chardev:ser0",
               "-qmp", f"unix:{qmp_path},server=on,wait=off", "-display", "none", "-no-reboot"]
        print("qemu: " + " ".join(cmd), flush=True)
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        ser = gt.Serial(proc, prefix + "-serial.log")
        qmp = gt.Qmp(qmp_path)
        t0 = time.time()
        if not ser.wait_for(r"root@pionix:[^\n]*# ", 900):
            print("no root shell")
            return 1
        ser.send("\n")
        time.sleep(1)
        rc, out = ser.run("for i in $(seq 1 200); do grep -q ready /home/pionix/.local/state/pionix/shell.log "
                          "2>/dev/null && break; sleep 2; done; grep -h ready /home/pionix/.local/state/pionix/shell.log; "
                          "cut -d' ' -f1 /proc/uptime", 460)
        print(f"desktop ready after {time.time() - t0:.0f} s (host clock); guest uptime {out.split()[-1] if out else '?'}")
        if not (gt.push_file(ser, "/tmp/as-user", gt.AS_USER) and gt.push_file(ser, "/tmp/snap.py", SNAP, "0644")):
            print("could not copy the helper scripts into the guest")
            return 1

        def snap(label):
            rc, out = ser.run(f"python3 /tmp/snap.py {label}", 120)
            for line in (out or "").splitlines():
                if line.startswith("{"):
                    s = json.loads(line)
                    snaps.append(s)
                    print(summarize(s).split("\n", 3)[1], flush=True)
                    return s
            print(f"snapshot {label} failed: {out[-300:] if out else ''}")
            return None

        time.sleep(90)
        snap("idle")
        time.sleep(30)
        snap("idle-2")
        qmp.screendump(prefix + "-idle.png")

        blog = "/tmp/browser-test.log"

        def browse(arg):
            ser.run(f"/tmp/as-user 'PIONIX_BROWSER_TEST_LOG={blog} pionix-browser {arg} >>/tmp/browser.out 2>&1 &'")

        def wait_event(pred, timeout):
            t1 = time.time()
            while time.time() - t1 < timeout:
                _rc, txt = ser.run(f"cat {blog} 2>/dev/null", 60)
                for line in (txt or "").splitlines():
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if pred(e):
                        return e
                time.sleep(5)
            return None

        browse("https://example.com")
        e = wait_event(lambda e: e.get("event") == "load-finished" and "example.com" in e.get("uri", ""), 400)
        print("example.com loaded" if e else "example.com NOT loaded")
        time.sleep(45)
        snap("browser-page")
        ser.run("pkill -f /usr/bin/pionix-browser; sleep 5; pkill -f WebKit; sleep 3; rm -f /tmp/browser-test.log")
        time.sleep(10)
        browse(YOUTUBE)
        e = wait_event(lambda e: e.get("event") == "load-finished" and "youtube.com" in e.get("uri", ""), 600)
        print("YouTube page loaded" if e else "YouTube page NOT loaded (timeout)")

        def audio_running():
            _rc, out = ser.run("cat /proc/asound/card*/pcm*p/sub*/status 2>/dev/null | grep -c RUNNING", 30)
            return bool(out) and out.strip().splitlines()[-1].strip() not in ("", "0")

        # YouTube usually starts by itself; with the emulated CPU it may still be
        # buffering minutes later. A click toggles play/pause, so it is only
        # used after waiting, and undone with a second click if it paused a
        # video that was about to start.
        playing = False
        for _ in range(12):
            time.sleep(15)
            playing = audio_running()
            if playing:
                break
        clicks = 0
        while not playing and clicks < 2:
            qmp.screendump(prefix + f"-youtube-before-click-{clicks + 1}.png")
            qmp.click(440, 400)  # centre of the player in the 1280x800 window
            clicks += 1
            for _ in range(6):
                time.sleep(15)
                playing = audio_running()
                if playing:
                    break
        print(("video playing (sound card RUNNING)" if playing else "video NOT confirmed playing")
              + f" after {clicks} click(s)", flush=True)
        play_checks = []
        for i in range(5):
            time.sleep(30)
            qmp.screendump(prefix + f"-youtube-{i}.png")
            play_checks.append(audio_running())
        print(f"playback checks every 30 s: {play_checks}", flush=True)
        s = snap("browser-youtube")
        if s is not None:
            s["playing"] = play_checks
        # where the memory of each browser process is: biggest mappings (smaps)
        rc, out = ser.run("for p in $(pgrep -f 'pionix-browser|WebKitWebProcess|WebKitNetworkProcess'); do "
                          "echo \"== $p $(tr '\\0' ' ' < /proc/$p/cmdline | cut -c1-80)\"; "
                          "awk '/^[0-9a-f]+-[0-9a-f]+ /{m=$6; if(m==\"\") m=\"[anon]\"} /^Rss:/{r[m]+=$2} "
                          "END{for(k in r) if(r[k]>4096) printf \"%8d kB %s\\n\", r[k], k}' /proc/$p/smaps | sort -rn | head -n 12; "
                          "grep -E 'RssAnon|RssFile|RssShmem|VmSwap' /proc/$p/status; done", 120)
        open(prefix + "-youtube-smaps.txt", "w").write(out or "")
        rc, out = ser.run("for p in $(pgrep -f WebKitWebProcess); do tr '\\0' '\\n' < /proc/$p/environ | "
                          "grep -E 'MSE_MAX|JSC_force|GST_PLUGIN_FEATURE_RANK'; done; "
                          "grep -E 'MemTotal|MemAvailable|Shmem:|AnonPages|Slab|PageTables|KernelStack' /proc/meminfo", 60)
        open(prefix + "-youtube-env.txt", "w").write(out or "")
        rc, out = ser.run("cat /tmp/browser.out | tail -n 40")
        open(prefix + "-browser-out.txt", "w").write(out or "")
        ser.run("pkill -f /usr/bin/pionix-browser; sleep 5")
        time.sleep(60)
        snap("after-close")
        ser.run("sync; poweroff", 10)
        time.sleep(15)
    finally:
        if proc and proc.poll() is None:
            proc.kill()
        if proc:
            proc.wait()
        shutil.rmtree(work, ignore_errors=True)
        with open(prefix + "-snapshots.jsonl", "w") as f:
            for s in snaps:
                f.write(json.dumps(s) + "\n")
        with open(prefix + "-summary.txt", "w") as f:
            f.write(f"image: {os.path.basename(img_src)}  RAM: {ram}\n\n")
            for s in snaps:
                f.write(summarize(s) + "\n\n")
        print(f"{len(snaps)} snapshots written to {prefix}-summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
