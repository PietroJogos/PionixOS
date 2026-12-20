#!/usr/bin/env python3
"""Pionix OS - automated boot test in QEMU (machine raspi3b or raspi4b).

Usage: qemu-boot-test.py <PionixOS-...img> <log-prefix>
       PIONIX_QEMU_MACHINE=raspi4b qemu-boot-test.py <img> <log-prefix>

raspi3b boots bcm2710-rpi-3-b-plus.dtb (Pi 3 B+); raspi4b boots
bcm2711-rpi-4-b.dtb (Pi 4 B, 2 GiB). QEMU's raspi4b has no PCIe, so it
emulates neither the USB (VL805 xHCI) nor the Gigabit Ethernet: the keyboard
test is skipped there and reported as not tested.

What it does (never touches physical disks; works on a temporary copy):
  boot 1: kernel/DTB/cmdline taken from the image's FAT partition, SD card
          image enlarged to 2 GiB to exercise the first-boot expansion.
          Waits for the startup screen, uses the serial terminal, types on the
          emulated USB keyboard, captures the emulated HDMI framebuffer, reboots.
  boot 2: checks persistence (boot counter, logs, expansion done once), powers off.

Limits: QEMU does not run the Raspberry Pi GPU firmware (bootcode.bin/start.elf),
so config.txt handling and the real boot ROM path are NOT tested here.
"""
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

VERSION = os.environ.get("PIONIX_VERSION", "0.0.3")
MACHINE = os.environ.get("PIONIX_QEMU_MACHINE", "raspi3b")
MACHINES = {
    # machine: (device tree in the FAT partition, RAM, USB keyboard emulated)
    "raspi3b": ("bcm2710-rpi-3-b-plus.dtb", "1G", True),
    "raspi4b": ("bcm2711-rpi-4-b.dtb", "2G", False),
}
DTB, RAM, HAS_USB = MACHINES[MACHINE]

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[=>]")
RESULTS = []


def record(ok, name, detail=""):
    RESULTS.append((ok, name, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""), flush=True)


class Qemu:
    def __init__(self, img, kernel, dtb, cmdline, workdir, tag, logprefix):
        self.mon_path = os.path.join(workdir, f"mon-{tag}.sock")
        self.log = open(f"{logprefix}-serial-{tag}.log", "wb")
        self.buf = b""
        self.lock = threading.Lock()
        cmd = [
            "qemu-system-aarch64", "-M", MACHINE, "-m", RAM,
            "-kernel", kernel, "-dtb", dtb, "-append", cmdline,
            "-drive", f"file={img},if=sd,format=raw",
            "-chardev", "stdio,id=ser0,signal=off", "-serial", "chardev:ser0",
            "-monitor", f"unix:{self.mon_path},server=on,wait=off",
        ] + (["-device", "usb-kbd"] if HAS_USB else []) + ["-display", "none", "-no-reboot"]
        print("qemu: " + " ".join(cmd), flush=True)
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT)
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            b = self.p.stdout.read1(4096) if hasattr(self.p.stdout, "read1") else self.p.stdout.read(1)
            if not b:
                break
            self.log.write(b)
            self.log.flush()
            with self.lock:
                self.buf += b

    def text(self):
        with self.lock:
            return ANSI.sub(b"", self.buf).replace(b"\r", b"").decode("utf-8", "replace")

    def wait_for(self, pattern, timeout, start=0):
        t0 = time.time()
        rx = re.compile(pattern)
        while time.time() - t0 < timeout:
            m = rx.search(self.text(), start)
            if m:
                return m
            if self.p.poll() is not None:
                return rx.search(self.text(), start)
            time.sleep(0.2)
        return None

    def send(self, s):
        self.p.stdin.write(s.encode())
        self.p.stdin.flush()

    def run(self, cmd, timeout=60):
        """Run a shell command on the serial terminal; return (rc, output)."""
        mark = len(self.text())
        self.send(f"echo @@B; {cmd}; echo @@E$?\n")
        m = self.wait_for(r"\n@@E(\d+)\n", timeout, mark)
        if not m:
            return None, self.text()[mark:]
        seg = self.text()[mark:m.end()]
        b = seg.find("\n@@B\n")
        out = seg[b + 5: seg.rfind("\n@@E")] if b >= 0 else seg
        return int(m.group(1)), out

    def monitor(self, command):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(self.mon_path)
        s.settimeout(5)
        time.sleep(0.3)
        try:
            s.recv(65536)
        except socket.timeout:
            pass
        s.sendall((command + "\n").encode())
        time.sleep(0.5)
        try:
            data = s.recv(65536)
        except socket.timeout:
            data = b""
        s.close()
        return data.decode("utf-8", "replace")

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        self.log.close()


KEYS = {" ": "spc", "/": "slash", "-": "minus", ".": "dot", "_": "shift-minus", "\n": "ret"}


def type_on_usb_keyboard(q, text):
    for ch in text:
        q.monitor("sendkey " + KEYS.get(ch, ch) + " 20")
        time.sleep(0.15)


def ppm_to_png(ppm_path, png_path):
    data = open(ppm_path, "rb").read()
    parts = data.split(maxsplit=4)
    if parts[0] != b"P6":
        raise ValueError("not a P6 ppm")
    w, h = int(parts[1]), int(parts[2])
    pix = parts[4][: w * h * 3]
    raw = b"".join(b"\x00" + pix[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    open(png_path, "wb").write(png)
    lit = sum(1 for i in range(0, len(pix), 3) if pix[i] | pix[i + 1] | pix[i + 2])
    return w, h, lit


def boot(img, kernel, dtb, cmdline, work, tag, logprefix):
    q = Qemu(img, kernel, dtb, cmdline, work, tag, logprefix)
    t0 = time.time()
    banner = (r"PIONIX OS\nVersion " + re.escape(VERSION) + r" Alpha\nArchitecture: ARM64\n"
              r"Hardware: (Raspberry Pi [34][^\n]*)\n(?:\(detected board: [^\n]*\)\n)?System initialized\.")
    m = q.wait_for(banner, 420)
    record(bool(m), f"[{tag}] startup screen shown on serial console",
           f"{time.time() - t0:.1f}s after power-on; {m.group(1) if m else '?'}")
    if not m:
        return q, False
    p = q.wait_for(r"root@pionix:[^\n]*# ", 120, m.end())
    record(bool(p), f"[{tag}] terminal: automatic login shell on ttyAMA0")
    if not p:
        return q, False
    q.send("\n")
    time.sleep(1)
    return q, True


def main():
    img_src, logprefix = sys.argv[1], sys.argv[2]
    os.makedirs(os.path.dirname(logprefix) or ".", exist_ok=True)
    work = tempfile.mkdtemp(prefix="pionix-qemu-")
    try:
        img = os.path.join(work, "sd.img")
        shutil.copyfile(img_src, img)
        size = os.path.getsize(img)
        target = 2 * 1024 ** 3
        while target < size:
            target *= 2
        os.truncate(img, target)
        record(True, "test SD image prepared", f"{size} -> {target} bytes (copy)")

        dump = subprocess.run(["sfdisk", "-d", img], capture_output=True, text=True).stdout
        start = int(re.search(r"sd\.img1 : start=\s*(\d+)", dump).group(1))
        env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
        fat = f"{img}@@{start * 512}"
        for f in ("Image", DTB, "cmdline.txt", "overlays/miniuart-bt.dtbo"):
            subprocess.run(["mcopy", "-n", "-i", fat, f"::{f}", os.path.join(work, os.path.basename(f))],
                           check=True, env=env)
        cmdline = open(os.path.join(work, "cmdline.txt")).read().strip()
        kernel = os.path.join(work, "Image")
        dtb = os.path.join(work, DTB)
        # QEMU does not run the Pi firmware, which applies config.txt's
        # dtoverlay=miniuart-bt (PL011 -> GPIO14/15 = ttyAMA0). Apply it here.
        fdtoverlay = os.environ.get("PIONIX_FDTOVERLAY") or shutil.which("fdtoverlay")
        if fdtoverlay:
            merged = os.path.join(work, "merged.dtb")
            r = subprocess.run([fdtoverlay, "-i", dtb, "-o", merged, os.path.join(work, "miniuart-bt.dtbo")])
            record(r.returncode == 0, "config.txt overlay miniuart-bt applied to the DTB (firmware emulation)")
            if r.returncode == 0:
                dtb = merged
        else:
            record(False, "fdtoverlay not found: miniuart-bt overlay not applied (serial console may stay silent)")

        # ---------------- boot 1 ----------------
        q, up = boot(img, kernel, dtb, cmdline, work, "boot1", logprefix)
        if up:
            transcript = []

            def run(cmd, timeout=60):
                rc, out = q.run(cmd, timeout)
                transcript.append(f"$ {cmd}\n{out}\n[rc={rc}]\n")
                return rc, out

            rc, out = run("cat /etc/os-release; uname -a")
            record(rc == 0 and 'NAME="Pionix OS"' in out, "system identifies as Pionix OS")
            record("-pionix" in out and "aarch64" in out, "kernel is *-pionix on aarch64",
                   (re.search(r"Linux pionix (\S+)", out) or [None, "?"])[1])
            rc, out = run("pionix-info")
            record(rc == 0 and f"Pionix OS {VERSION} Alpha" in out, "pionix-info runs")
            rc, out = run("cat /var/log/pionix/expand.log; df -m / | tail -n1")
            mb = re.search(r"\s(\d+)\s+\d+\s+\d+\s+\d+%\s+/\s*$", out, re.M)
            record(bool(mb) and int(mb.group(1)) > 1500, "first boot expanded root FS to fill the (2 GiB) card",
                   f"root size {mb.group(1) if mb else '?'} MiB")
            rc, out = run("cat /proc/consoles; cat /sys/class/graphics/fb0/virtual_size")
            record(rc == 0 and "tty1" in out, "HDMI framebuffer console (fb0 + tty1) active", out.strip().replace("\n", " | "))
            # 0.0.2: tty1 (HDMI) logs in the desktop user and starts the Pionix
            # Desktop. QEMU raspi3b has no VC4 KMS, so the session must fall back
            # (GPU -> pixman -> text console) and leave a usable shell on tty1.
            rc, out = run("for i in $(seq 1 60); do grep -q 'exited rc=.*(WLR_RENDERER=pixman)' /home/pionix/.local/state/pionix/session.log "
                          "2>/dev/null && ! pgrep -x labwc >/dev/null && break; sleep 2; done; "
                          "cat /home/pionix/.local/state/pionix/session.log; ps | grep -c '[l]abwc'", 150)
            # both attempts must really have run (not just the word "pixman" in labwc's own help text)
            # GPU first, then pixman; with no vc4/v3d DRM device at all (QEMU raspi*)
            # the session skips the GPU attempt and goes straight to pixman
            skipped = "no vc4/v3d GPU driver: software rendering (pixman)" in out
            tried = ((skipped or "starting labwc (WLR_RENDERER=auto)" in out)
                     and "starting labwc (WLR_RENDERER=pixman)" in out
                     and "(WLR_RENDERER=pixman)\n" in out.replace("\r", ""))
            record(tried and "had started" not in out and out.strip().endswith("0"),
                   "desktop session without GPU falls back to the text console (GPU -> pixman -> console)")
            rc, out = run("ps -o user,args | grep -E '^ *pionix +-?sh' | head -n 2")
            record("pionix" in out, "tty1 shell runs as the desktop user 'pionix'", out.strip().replace("\n", " | "))
            rc, out = run("ls /dev/dri 2>&1; lsmod 2>/dev/null | grep -c vc4")
            transcript.append(out)
            rc, out = run("cat /proc/device-tree/model; echo; cat /proc/cmdline; readlink -f /dev/root; "
                          "awk '$5 == \"/\"' /proc/self/mountinfo; free -m; swapon -s 2>/dev/null || cat /proc/swaps")
            record("PARTUUID=50494f4e-02" in out, "root filesystem found by PARTUUID (any boot device)",
                   out.strip().splitlines()[0] if out.strip() else "")
            record("zram0" in out, "compressed swap in RAM (zram) active",
                   " ".join(l for l in out.splitlines() if "zram" in l)[:120])
            rc, out = run("grep -E '^N:|^H:' /proc/bus/input/devices")
            if HAS_USB:
                record("kbd" in out, "USB keyboard detected by the kernel (input handler kbd)",
                       " ".join(l for l in out.splitlines() if l.startswith("N:")))
            # Emulation lag can delay key releases past the 250 ms autorepeat
            # delay ("tooouch"); slow autorepeat down for the duration of the test.
            run("rm -f /tmp/kbd-ok; kbdrate -s -d 1000 -r 2 < /dev/tty1")
            ok_kbd = False
            attempt = 0
            for attempt in ((1, 2) if HAS_USB else ()):
                q.monitor("sendkey ret 20")
                time.sleep(1)
                type_on_usb_keyboard(q, "touch /tmp/kbd-ok\n")
                time.sleep(3)
                rc, out = run("ls /tmp/kbd-ok")
                if rc == 0:
                    ok_kbd = True
                    break
            if HAS_USB:
                record(ok_kbd, "keys typed on the USB keyboard reach the tty1 (HDMI) shell",
                       f"attempt {attempt}")
            else:
                print(f"NOT TESTED  USB keyboard: QEMU {MACHINE} emulates no USB controller", flush=True)
            run("kbdrate -s -d 250 -r 30 < /dev/tty1")
            ppm = os.path.join(work, "screen.ppm")
            q.monitor(f"screendump {ppm}")
            time.sleep(1)
            if os.path.exists(ppm):
                w, h, lit = ppm_to_png(ppm, f"{logprefix}-hdmi-boot1.png")
                record(lit > 1000, "HDMI framebuffer shows text (screendump)", f"{w}x{h}, {lit} lit pixels")
            else:
                record(False, "HDMI framebuffer screendump")
            rc, out = run("pionix-diag", 90)
            res = re.search(r"RESULT: (\d+) OK, (\d+) WARN", out)
            record(bool(res), "pionix-diag runs", res.group(0) if res else "")
            rc, out = run("cat /var/log/pionix/init.log")
            fails = re.findall(r"<<< (\S+) rc=([1-9]\d*)", out)
            record(rc == 0 and "rcS complete" in out and not fails, "all init scripts succeeded (init.log)",
                   ", ".join(f"{a} rc={b}" for a, b in fails))
            # boot timing: kernel start -> end of rcS, and the slowest init scripts
            starts = {n: float(t) for t, n in re.findall(r"\[([0-9.]+)s\] >>> (\S+) start", out)}
            ends = {n: float(t) for t, n in re.findall(r"\[([0-9.]+)s\] <<< (\S+) rc=", out)}
            slow = sorted(((ends[n] - starts[n], n) for n in starts if n in ends), reverse=True)[:4]
            done = re.search(r"\[([0-9.]+)s\] rcS complete", out)
            print("INFO  boot timing (emulated, much slower than hardware): rcS complete at "
                  f"{done.group(1) if done else '?'}s; slowest: " + ", ".join(f"{n} {d:.1f}s" for d, n in slow), flush=True)
            transcript.append("boot timing: " + (done.group(0) if done else "?") + "; " +
                              ", ".join(f"{n} {d:.1f}s" for d, n in slow))
            run("cat /var/log/pionix/boot.log; ls -l /var/log /var/log/pionix; free -m; ps")
            rc, out = run("dmesg | grep -cE 'Oops|[[:space:]]BUG:|Call trace|Kernel panic'")
            record(out.strip().endswith("0"), "no kernel Oops/BUG/panic during boot 1", out.strip())
            mark = len(q.text())
            q.send("reboot\n")
            r = q.wait_for(r"reboot: Restarting system", 120, mark)
            record(bool(r), "reboot command restarts the system")
            try:
                q.p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                pass
            open(f"{logprefix}-transcript-boot1.txt", "w").write("\n".join(transcript))
        q.kill()

        # ---------------- boot 2 ----------------
        q, up = boot(img, kernel, dtb, cmdline, work, "boot2", logprefix)
        if up:
            transcript = []
            rc, out = q.run("cat /var/lib/pionix/bootcount; ls /var/log/pionix")
            transcript.append(out)
            record(out.strip().startswith("2"), "boot counter persisted across reboot", out.split()[0] if out.split() else "")
            record("boot.log.1" in out, "previous boot log kept (boot.log.1)")
            rc, out = q.run("grep -c expand: /var/log/pionix/boot.log; grep -c '^=== expand' /var/log/pionix/expand.log")
            transcript.append(out)
            nums = out.split()
            record(nums[-1:] == ["1"], "root expansion ran exactly once", " ".join(nums))
            rc, out = q.run("cat /var/log/pionix/boot.log.1 | tail -n 3")
            transcript.append(out)
            record("reboot requested" in out or "going down" in out, "shutdown of boot 1 was logged")
            rc, out = q.run("dmesg | grep -cE 'Oops|[[:space:]]BUG:|Call trace|Kernel panic'")
            transcript.append(out)
            record(out.strip().endswith("0"), "no kernel Oops/BUG/panic during boot 2", out.strip())
            open(f"{logprefix}-transcript-boot2.txt", "w").write("\n".join(transcript))
            mark = len(q.text())
            q.send("poweroff\n")
            r = q.wait_for(r"reboot: (Power down|System halted)", 120, mark)
            record(bool(r), "poweroff command shuts the system down", r.group(0) if r else "")
        q.kill()
    finally:
        shutil.rmtree(work, ignore_errors=True)

    npass = sum(1 for r in RESULTS if r[0])
    with open(f"{logprefix}-results.txt", "w") as f:
        for ok, name, detail in RESULTS:
            f.write(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else "") + "\n")
        f.write(f"SUMMARY: {npass} passed, {len(RESULTS) - npass} failed\n")
    print(f"SUMMARY: {npass} passed, {len(RESULTS) - npass} failed")
    sys.exit(0 if npass == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
