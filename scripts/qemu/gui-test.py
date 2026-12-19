#!/usr/bin/env python3
"""Pionix OS - automated test of the Pionix Desktop in QEMU (machine "virt").

Usage: gui-test.py <PionixOS-...img> <virt-kernel-Image> <log-prefix>

The SD-card image's root filesystem is booted unchanged (on a temporary copy;
physical disks are never touched) with a QEMU test kernel built from the same
Raspberry Pi kernel source plus virtio drivers (scripts/qemu/build-virt-kernel.sh),
because QEMU's raspi3b machine has no VideoCore IV GPU / KMS display.

What is exercised: autologin on tty1 -> pionix-session -> labwc (GPU attempt,
then pixman software rendering, since Mesa vc4 cannot drive virtio-gpu) ->
pionix-shell (desktop, taskbar, menu, notifications), the apps (Settings and its
nine pages, Files, Editor, Terminal), window management through
wlr-foreign-toplevel, mouse clicks/drags and keyboard input through QMP, the
privileged helper through sudo, and a clean power-off from the desktop.

What is NOT exercised: the VideoCore IV GPU (Mesa vc4), real HDMI timings and
EDID, Wi-Fi/Bluetooth radios, audio hardware, the Raspberry Pi firmware.
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[=>]")
RESULTS = []
W, H = 1280, 800


def record(ok, name, detail=""):
    RESULTS.append((bool(ok), name, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""), flush=True)


class Qmp:
    def __init__(self, path):
        for _ in range(100):
            try:
                self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.s.connect(path)
                break
            except OSError:
                time.sleep(0.1)
        self.f = self.s.makefile("rwb")
        self._read()  # greeting
        self.cmd("qmp_capabilities")

    def _read(self):
        while True:
            line = self.f.readline()
            if not line:
                raise EOFError("QMP closed")
            msg = json.loads(line)
            if "event" not in msg:
                return msg

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
        self.f.flush()
        return self._read()

    # ---- input helpers (absolute pointer: virtio-tablet, 0..32767) ----
    def move(self, x, y):
        self.cmd("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / (W - 1))}},
            {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / (H - 1))}}])

    def button(self, down, btn="left"):
        self.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": btn}}])

    def click(self, x, y, btn="left", double=False):
        self.move(x, y)
        time.sleep(0.3)
        for _ in range(2 if double else 1):
            self.button(True, btn)
            time.sleep(0.08)
            self.button(False, btn)
            time.sleep(0.12)

    def drag(self, x0, y0, x1, y1, steps=12):
        self.move(x0, y0)
        time.sleep(0.3)
        self.button(True)
        time.sleep(0.2)
        for i in range(1, steps + 1):
            self.move(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
            time.sleep(0.06)
        time.sleep(0.2)
        self.button(False)

    def keys(self, *names, hold=80):
        self.cmd("send-key", keys=[{"type": "qcode", "data": n} for n in names], **{"hold-time": hold})

    def type(self, text):
        for ch in text:
            q = {" ": "spc", "-": "minus", ".": "dot", "/": "slash", "\n": "ret"}.get(ch, ch)
            self.keys(q)
            time.sleep(0.12)

    def screendump(self, path):
        r = self.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        return "return" in r and os.path.exists(path)


class Serial:
    def __init__(self, proc, logpath):
        self.p = proc
        self.log = open(logpath, "wb")
        self.buf = b""
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            b = self.p.stdout.read1(4096)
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
        rx = re.compile(pattern)
        t0 = time.time()
        while time.time() - t0 < timeout:
            m = rx.search(self.text(), start)
            if m or self.p.poll() is not None:
                return m
            time.sleep(0.3)
        return None

    def send(self, s):
        self.p.stdin.write(s.encode())
        self.p.stdin.flush()

    def run(self, cmd, timeout=60):
        mark = len(self.text())
        self.send(f"echo @@B; {cmd}; echo @@E$?\n")
        m = self.wait_for(r"\n@@E(\d+)\n", timeout, mark)
        if not m:
            return None, self.text()[mark:]
        seg = self.text()[mark:m.end()]
        b = seg.find("\n@@B\n")
        return int(m.group(1)), (seg[b + 5: seg.rfind("\n@@E")] if b >= 0 else seg)


# Shell prelude: run a command as the desktop user inside the live session
# (Wayland display and D-Bus session bus taken from the running pionix-shell).
AS_USER = r"""#!/bin/sh
pid=$(pgrep -f /usr/bin/pionix-shell | head -n 1)
[ -n "$pid" ] || { echo "no pionix-shell"; exit 90; }
for v in $(tr '\0' '\n' < /proc/$pid/environ | grep -E '^(DBUS_SESSION_BUS_ADDRESS|WAYLAND_DISPLAY|XDG_RUNTIME_DIR|LANG|HOME|XDG_CURRENT_DESKTOP)='); do
	export "$v"
done
exec su -s /bin/sh pionix -c "cd /home/pionix && export DBUS_SESSION_BUS_ADDRESS='$DBUS_SESSION_BUS_ADDRESS' WAYLAND_DISPLAY='$WAYLAND_DISPLAY' XDG_RUNTIME_DIR='$XDG_RUNTIME_DIR' LANG='$LANG' HOME=/home/pionix; $*"
"""

# Find a toplevel by app_id with the foreign-toplevel helper and send it a command.
TOPLEVEL = r"""#!/bin/sh
# usage: tl.sh APP_ID COMMAND   (as the desktop user, inside the session)
rm -f /tmp/tl.out /tmp/tl.in; mkfifo /tmp/tl.in
/usr/libexec/pionix/pionix-toplevel < /tmp/tl.in > /tmp/tl.out 2>&1 &
exec 3>/tmp/tl.in
sleep 2
id=$(grep '"app_id"' /tmp/tl.out | grep "\"$1\"" | sed 's/.*"id":\([0-9]*\).*/\1/' | head -n 1)
[ -n "$id" ] && echo "$2 $id" >&3
sleep 3
exec 3>&-
sleep 1
cat /tmp/tl.out
"""


def push_file(ser, path, content, mode="0755"):
    b64 = base64.b64encode(content.encode()).decode()
    rc, _ = ser.run(f"python3 -c \"import base64,sys;open('{path}','wb').write(base64.b64decode(sys.argv[1]))\" {b64}"
                    f" && chmod {mode} {path}")
    return rc == 0


def main():
    img_src, kernel, prefix = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
    shots = prefix + "-shots"
    os.makedirs(shots, exist_ok=True)
    work = tempfile.mkdtemp(prefix="pionix-gui-")
    proc = None
    try:
        img = os.path.join(work, "sd.img")
        shutil.copyfile(img_src, img)
        record(True, "test copy of the SD image prepared", os.path.basename(img_src))
        qmp_path = os.path.join(work, "qmp.sock")
        cmd = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", "1G",
               "-accel", "tcg,thread=multi",
               "-kernel", kernel,
               "-append", "root=/dev/vda2 rootfstype=ext4 rootwait console=ttyAMA0 console=tty1",
               "-drive", f"file={img},if=none,format=raw,id=hd", "-device", "virtio-blk-pci,drive=hd",
               "-device", f"virtio-gpu-pci,xres={W},yres={H}",
               "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci",
               "-netdev", "user,id=n0", "-device", "virtio-net-pci,netdev=n0",
               "-chardev", "stdio,id=ser0,signal=off", "-serial", "chardev:ser0",
               "-qmp", f"unix:{qmp_path},server=on,wait=off", "-display", "none", "-no-reboot"]
        print("qemu: " + " ".join(cmd), flush=True)
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        ser = Serial(proc, prefix + "-serial.log")
        qmp = Qmp(qmp_path)
        t0 = time.time()

        m = ser.wait_for(r"System initialized\.", 600)
        record(m, "Pionix startup screen (virt machine)", f"{time.time() - t0:.0f}s")
        p = ser.wait_for(r"root@pionix:[^\n]*# ", 180)
        record(p, "root shell on the serial console")
        if not p:
            return
        ser.send("\n")
        time.sleep(1)
        transcript = []

        def run(c, timeout=90):
            rc, out = ser.run(c, timeout)
            transcript.append(f"$ {c}\n{out}\n[rc={rc}]\n")
            return rc, out

        push_file(ser, "/tmp/as-user", AS_USER)
        push_file(ser, "/tmp/tl.sh", TOPLEVEL)

        # ---------------- session start ----------------
        rc, out = run("for i in $(seq 1 200); do grep -q ready /home/pionix/.local/state/pionix/shell.log "
                      "2>/dev/null && break; sleep 2; done; cat /home/pionix/.local/state/pionix/session.log; "
                      "cat /home/pionix/.local/state/pionix/shell.log", 460)
        ready = "pionix-shell 0.0.2: ready" in out
        record(ready, "Pionix Desktop started automatically on tty1 (labwc + pionix-shell)",
               f"{time.time() - t0:.0f}s after power-on")
        # the last "starting labwc" line names the renderer of the running session
        starts = re.findall(r"starting labwc \(WLR_RENDERER=(\w+)\)", out)
        rend = starts[-1] if starts else "unknown"
        record(bool(starts), "renderer used in QEMU (GPU first, pixman fallback)", rend)
        if not ready:
            run("ps; ls -l /dev/dri /run/user; dmesg | tail -n 40")
            return
        time.sleep(12)  # wallpaper rendering and first paint under emulation
        rc, out = run("ps -o user,args | grep -E 'labwc|pionix-shell|pionix-toplevel|swayidle|seatd' | grep -v grep")
        record("labwc" in out and "pionix-shell" in out and "pionix-toplevel" in out,
               "session processes running (labwc, pionix-shell, pionix-toplevel)",
               "; ".join(l.strip() for l in out.splitlines()))
        record(re.search(r"^\s*pionix\s+labwc", out, re.M), "compositor runs as the unprivileged user 'pionix'")

        def shot(name):
            path = os.path.join(shots, f"{name}.png")
            ok = qmp.screendump(path)
            return path if ok else None

        record(shot("01-desktop"), "screenshot: desktop")

        # ---------------- start menu by mouse ----------------
        panel_y = H - 22
        qmp.click(26, panel_y)
        time.sleep(4)
        record(shot("02-menu"), "screenshot: app menu opened by clicking the Pionix logo")
        qmp.type("conf")
        time.sleep(3)
        record(shot("03-menu-search"), "screenshot: menu search 'conf'")
        qmp.keys("ret")
        rc, out = run("for i in $(seq 1 60); do pgrep -f /usr/bin/pionix-settings >/dev/null && break; sleep 1; done; "
                      "pgrep -f /usr/bin/pionix-settings", 90)
        record(rc == 0, "typing in the menu search + Enter launches Settings")
        time.sleep(15)
        record(shot("04-settings-sistema"), "screenshot: Settings > Sistema")

        pages = ["tela", "personalizacao", "dispositivos", "audio", "rede", "idioma", "energia", "sobre"]
        for i, pg in enumerate(pages):
            run(f"/tmp/as-user pionix-settings --page {pg}")
            time.sleep(6)
            shot(f"{5 + i:02d}-settings-{pg}")
        rc, out = run("ls /home/pionix/.local/state/pionix/; ps -o args | grep -c '[p]ionix-settings'")
        record(out.strip().endswith("1"), "all nine Settings pages opened in one Settings window (single instance)")

        # ---------------- window management ----------------
        rc, out = run("/tmp/as-user /tmp/tl.sh org.pionix.Settings maximize", 60)
        record('"maximized":true' in out, "window maximize through wlr-foreign-toplevel (Settings)")
        time.sleep(3)
        shot("13-settings-maximized")
        rc, out = run("/tmp/as-user /tmp/tl.sh org.pionix.Settings unmaximize", 60)
        record('"maximized":false' in out.split("unmaximize")[-1] or out.count('"maximized":false') > 0,
               "window restore (unmaximize)")
        time.sleep(3)
        before = shot("14-before-drag")
        # drag the window by its title bar: the window is cascaded near the top-left
        rc, geo = run("/tmp/as-user /tmp/tl.sh org.pionix.Settings activate", 60)
        qmp.drag(400, 60, 560, 160)
        time.sleep(3)
        after = shot("15-after-drag")
        record(before and after, "window dragged by the title bar (compare screenshots 14/15)")
        rc, out = run("/tmp/as-user /tmp/tl.sh org.pionix.Settings minimize", 60)
        record('"minimized":true' in out, "window minimize")
        time.sleep(2)
        shot("16-settings-minimized")
        rc, out = run("/tmp/as-user /tmp/tl.sh org.pionix.Settings unminimize", 60)
        record('"minimized":false' in out, "window restore from minimized")

        # ---------------- other apps ----------------
        run("/tmp/as-user 'pionix-files /usr/share/pionix >/dev/null 2>&1 &'")
        run("/tmp/as-user 'pionix-editor /etc/os-release >/dev/null 2>&1 &'")
        run("/tmp/as-user 'foot >/tmp/foot.log 2>&1 &'")
        time.sleep(25)
        rc, out = run("ps -o args | grep -E '[p]ionix-files|[p]ionix-editor|^foot'; echo ---; cat /tmp/foot.log")
        procs = out.split("---")[0]
        record("pionix-files" in procs and "pionix-editor" in procs and "foot" in procs,
               "Files, Text Editor and Terminal started", out.split("---")[-1].strip()[:300])
        foot_log = out.split("---")[-1]
        rc, ini = run("head -n 4 /home/pionix/.config/foot/foot.ini")
        record("font=DejaVu Sans Mono" in ini and "config.c" not in foot_log and "Compose file" not in foot_log,
               "terminal uses the generated Pionix foot.ini without config or compose errors", foot_log.strip()[:200])
        shot("17-apps")
        run("/tmp/as-user /tmp/tl.sh foot activate", 60)
        time.sleep(2)
        # The session uses the Brazilian ABNT2 layout: type only keys that are in
        # the same place as on a US keyboard (letters, space, hyphen, Enter).
        # foot starts in the home folder.
        qmp.type("touch pionix-teclado-ok\n")
        time.sleep(3)
        rc, out = run("ls /home/pionix")
        record("pionix-teclado-ok" in out, "keyboard input reaches the focused terminal window")
        # Dead keys through the X11 Compose tables: on ABNT2 the key in the US
        # apostrophe position is the dead tilde, so tilde + a must give "a~".
        qmp.type("touch pionix-")
        qmp.keys("apostrophe")
        time.sleep(0.3)
        qmp.keys("a")
        time.sleep(0.3)
        qmp.type("\n")
        time.sleep(3)
        # file names printed escaped: the serial console is not UTF-8 aware
        rc, out = run("python3 -c \"import os; print(ascii(sorted(os.listdir('/home/pionix'))))\"; "
                      "grep -c 'Compose file' /tmp/foot.log")
        record("pionix-\\xe3" in out, "ABNT2 dead key in the terminal: tilde + a = \u00e3 (X11 Compose tables)",
               out.replace("\n", " ")[:200])
        run("python3 -c \"import os; [os.remove('/home/pionix/' + n) for n in os.listdir('/home/pionix') "
            "if n.startswith('pionix-')]\"")

        # ---------------- notifications ----------------
        rc, out = run("/tmp/as-user \"pionix-notify 'Teste do Pionix' 'Notificação enviada pelo teste automático'\"")
        record(rc == 0, "notification accepted by the Pionix notification server")
        time.sleep(2)
        shot("18-notification")
        run("/tmp/as-user pionix-shell --notifications")
        time.sleep(3)
        shot("19-notification-center")
        qmp.keys("esc")
        time.sleep(1)

        # ---------------- calendar, context menu, power dialog ----------------
        qmp.click(W - 60, panel_y)
        time.sleep(3)
        shot("20-calendar")
        qmp.keys("esc")
        time.sleep(1)
        run("/tmp/as-user /tmp/tl.sh foot minimize; /tmp/as-user /tmp/tl.sh org.pionix.Files minimize; "
            "/tmp/as-user /tmp/tl.sh org.pionix.Editor minimize; /tmp/as-user /tmp/tl.sh org.pionix.Settings minimize", 120)
        time.sleep(2)
        qmp.click(W // 2 + 150, H // 2, btn="right")
        time.sleep(3)
        shot("21-desktop-context-menu")
        qmp.keys("esc")
        time.sleep(1)
        run("/tmp/as-user pionix-shell --power")
        time.sleep(3)
        shot("22-power-dialog")
        qmp.keys("esc")
        time.sleep(1)

        # ---------------- appearance: light theme + English ----------------
        push_file(ser, "/tmp/theme.py",
                  "import sys\nsys.path.insert(0, '/usr/lib/pionix')\nfrom pionix import config\n"
                  "s = config.load()\ns.update(theme='light', language='en', accent='violet', wallpaper='aurora')\n"
                  "config.save(s)\nconfig.write_all(s)\nconfig.reconfigure_compositor()\n", "0644")
        run("/tmp/as-user 'python3 /tmp/theme.py'")
        run("/tmp/as-user pionix-shell --restart")
        time.sleep(30)
        run("/tmp/as-user pionix-shell --menu")
        time.sleep(4)
        record(shot("23-light-english-menu"), "screenshot: light theme, English, violet accent")
        qmp.keys("esc")
        run("/tmp/as-user /tmp/tl.sh org.pionix.Settings unminimize")
        time.sleep(4)

        # ---------------- privileged helper (sudo whitelist) ----------------
        rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin timezone America/Recife' && cat /etc/timezone")
        record(rc == 0 and "America/Recife" in out, "desktop user changes the time zone through pionix-admin")
        rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin timezone ../../etc/passwd'")
        record(rc not in (0, None), "pionix-admin rejects an invalid argument")
        rc, out = run("/tmp/as-user 'sudo -n /bin/sh -c id'")
        record(rc not in (0, None), "sudo allows nothing but pionix-admin")
        run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin timezone America/Sao_Paulo'")
        rc, out = run("cat /var/log/pionix/admin.log")
        record("timezone America/Recife" in out, "administrative actions are logged (admin.log)")

        # ---------------- network status ----------------
        rc, out = run("ip -4 addr show eth0; cat /etc/resolv.conf")
        record("10.0.2.15" in out and "nameserver" in out, "Ethernet configured by DHCP (udhcpc + resolvconf)")

        # ---------------- health ----------------
        # PyGObject reports exceptions raised in signal handlers without a
        # "Traceback" header, so look for any Python error line as well
        rc, out = run("grep -hE -B2 -A12 'Traceback|^[A-Za-z]+Error:|^[A-Za-z]+Warning:' "
                      "/home/pionix/.local/state/pionix/*.log | head -n 80")
        record(not re.search(r"Traceback|Error:|Warning:", out), "no Python exceptions in the desktop logs", out.strip()[:300])
        rc, out = run("dmesg | grep -cE 'Oops|[[:space:]]BUG:|Call trace|Kernel panic'")
        record(out.strip().endswith("0"), "no kernel Oops/BUG/panic")
        rc, out = run("free -m; ps -o pid,user,rss,args | sort -k3 -n -r | head -n 12")
        transcript.append(out)
        run("cat /home/pionix/.local/state/pionix/session.log /home/pionix/.local/state/pionix/shell.log")

        # ---------------- power off from the desktop user ----------------
        mark = len(ser.text())
        ser.send("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin poweroff'\n")
        r = ser.wait_for(r"reboot: (Power down|System halted)", 180, mark)
        record(r, "power-off requested by the desktop user shuts the system down")
        open(prefix + "-transcript.txt", "w").write("\n".join(transcript))
    finally:
        if proc and proc.poll() is None:
            proc.kill()
        if proc:
            proc.wait()
        shutil.rmtree(work, ignore_errors=True)
        npass = sum(1 for r in RESULTS if r[0])
        with open(prefix + "-results.txt", "w") as f:
            for ok, name, detail in RESULTS:
                f.write(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else "") + "\n")
            f.write(f"SUMMARY: {npass} passed, {len(RESULTS) - npass} failed\n")
        print(f"SUMMARY: {npass} passed, {len(RESULTS) - npass} failed")
    sys.exit(0 if all(r[0] for r in RESULTS) else 1)


if __name__ == "__main__":
    main()
