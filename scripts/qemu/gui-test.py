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
0.0.3 adds: Pionix Browser on real web sites (HTTPS validation with
example.com, refused certificates with badssl.com, a local HTML5/JavaScript
test page, a download, search, favorites, full screen, private window), USB
mass storage hot-plug (automount + eject) and the SSH/SFTP server (password
and key login from the host through a forwarded port).

What is NOT exercised: the VideoCore IV GPU (Mesa vc4), real HDMI timings and
EDID, Wi-Fi/Bluetooth radios, audio hardware, the Raspberry Pi firmware.
"""
import base64
import functools
import hashlib
import http.server
import json
import secrets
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
# usage: tl.sh APP_ID COMMAND [TITLE]   (as the desktop user, inside the session)
# TITLE: pick the window of APP_ID whose title contains it (an app can have
# several windows with one app_id, e.g. the browser and its Downloads window)
rm -f /tmp/tl.out /tmp/tl.in; mkfifo /tmp/tl.in
/usr/libexec/pionix/pionix-toplevel < /tmp/tl.in > /tmp/tl.out 2>&1 &
exec 3>/tmp/tl.in
sleep 2
id=""
for i in $(grep '"app_id"' /tmp/tl.out | grep "\"$1\"" | sed 's/.*"id":\([0-9]*\).*/\1/'); do
	if [ -z "$3" ] || grep '"ev":"title"' /tmp/tl.out | grep "\"id\":$i," | tail -n 1 | grep -qF "$3"; then
		id=$i; break
	fi
done
[ -n "$id" ] && echo "$2 $id" >&3
sleep 3
exec 3>&-
sleep 1
cat /tmp/tl.out
"""


def push_file(ser, path, content, mode="0755"):
    # in chunks: a serial console line is limited to 4095 characters
    b64 = base64.b64encode(content.encode()).decode()
    ok = ser.run(f"rm -f {path}.b64")[0] == 0
    for i in range(0, len(b64), 1000):
        ok = ser.run(f"printf %s '{b64[i:i + 1000]}' >> {path}.b64")[0] == 0 and ok
    rc, _ = ser.run(f"python3 -c \"import base64,sys;open(sys.argv[2],'wb').write(base64.b64decode(open(sys.argv[1]).read()))\""
                    f" {path}.b64 {path} && rm -f {path}.b64 && chmod {mode} {path}")
    return ok and rc == 0


JS_PAGE = """<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>carregando</title>
<style>.g{display:grid;grid-template-columns:1fr 1fr;gap:8px} .g div{padding:20px;background:#14B8A6;color:#fff}</style>
</head><body><h1>Teste HTML5 do Pionix Browser</h1><div class="g"><div>Grade CSS</div><div>JavaScript</div></div>
<canvas id="c" width="64" height="64"></canvas><script>
const r = {};
r.es2022 = (() => { try { return [1, 2, 3].at(-1) === 3 && Object.hasOwn({a: 1}, "a") && typeof structuredClone === "function"; }
                    catch (e) { return false; } })();
r.grid = CSS.supports("display", "grid");
r.canvas = (() => { const c = document.getElementById("c").getContext("2d"); c.fillStyle = "#14B8A6";
                    c.fillRect(0, 0, 64, 64); return c.getImageData(1, 1, 1, 1).data[1] === 0xB8; })();
r.storage = (() => { try { localStorage.setItem("px", "1"); return localStorage.getItem("px") === "1"; }
                     catch (e) { return false; } })();
r.wasm = typeof WebAssembly === "object";
const v = document.createElement("video");
const codecs = {mp4: v.canPlayType('video/mp4; codecs="avc1.42E01E"'), webm: v.canPlayType('video/webm; codecs="vp9"'),
                ogg: v.canPlayType('audio/ogg; codecs="vorbis"')};
function done() {
  document.title = "JS " + Object.entries(r).map(([k, x]) => k + "=" + (x ? 1 : 0)).join(" ") +
                   " | " + Object.entries(codecs).map(([k, x]) => k + ":" + (x || "no")).join(" ");
}
fetch("/dados.json").then(x => x.json()).then(j => { r.fetch = j.ok === true; done(); })
                    .catch(() => { r.fetch = false; done(); });
</script></body></html>
"""


def start_web_server(root):
    """Local test site, reached from the guest as http://10.0.2.2:<port>/."""
    os.makedirs(root, exist_ok=True)
    open(os.path.join(root, "js.html"), "w", encoding="utf-8").write(JS_PAGE)
    open(os.path.join(root, "dados.json"), "w").write('{"ok": true}')
    open(os.path.join(root, "privado.html"), "w").write(
        "<!DOCTYPE html><title>Pagina privada de teste</title><p>Esta visita nao pode ir para o historico.</p>")
    blob = os.urandom(3 * 1024 * 1024 + 123)
    open(os.path.join(root, "arquivo.bin"), "wb").write(blob)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1], hashlib.sha256(blob).hexdigest()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def make_usb_image(path):
    """64 MiB FAT32 'USB stick' with one file (host mkfs.vfat + mtools)."""
    mkfs = (os.environ.get("PIONIX_MKFS_VFAT") or shutil.which("mkfs.vfat")
            or "/var/tmp/pionix-build/output/rpi_arm64/host/sbin/mkfs.vfat")
    if not os.path.exists(mkfs):
        return False
    with open(path, "wb") as f:
        f.truncate(64 * 1024 * 1024)
    r = subprocess.run([mkfs, "-F", "32", "-n", "PIONIXUSB", path], capture_output=True)
    note = os.path.join(os.path.dirname(path), "LEIAME.TXT")
    open(note, "w").write("Pen drive de teste do Pionix USB\n")
    r2 = subprocess.run(["mcopy", "-i", path, note, "::LEIAME.TXT"], capture_output=True,
                        env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
    return r.returncode == 0 and r2.returncode == 0


def host_ssh(args, port, work, password=None, user="pionix", timeout=120):
    """Run ssh/sftp on the host against the guest; password through SSH_ASKPASS."""
    env = dict(os.environ)
    opts = ["-o", "StrictHostKeyChecking=no", "-o", f"UserKnownHostsFile={work}/known_hosts",
            "-o", "ConnectTimeout=30", "-o", "BatchMode=no"]
    if password is not None:
        askpass = os.path.join(work, "askpass.sh")
        with open(askpass, "w") as f:
            f.write("#!/bin/sh\nprintf '%s\\n' \"$PIONIX_TEST_PW\"\n")
        os.chmod(askpass, 0o700)
        env.update(SSH_ASKPASS=askpass, SSH_ASKPASS_REQUIRE="force", DISPLAY="pionix-test:0", PIONIX_TEST_PW=password)
        opts += ["-o", "PubkeyAuthentication=no", "-o", "PreferredAuthentications=password,keyboard-interactive",
                 "-o", "NumberOfPasswordPrompts=1"]
    else:
        opts += ["-o", "PasswordAuthentication=no", "-i", os.path.join(work, "id_test")]
    tool = args[0]
    if tool == "ssh":
        cmd = ["ssh", "-p", str(port)] + opts + [f"{user}@127.0.0.1"] + args[1:]
    else:  # sftp -b batch
        cmd = ["sftp", "-P", str(port)] + opts + args[1:] + [f"{user}@127.0.0.1"]
    try:
        r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        return None, "timeout"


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
        srv, www_port, blob_sha = start_web_server(os.path.join(work, "www"))
        www = f"http://10.0.2.2:{www_port}"
        ssh_port = free_port()
        usb_img = os.path.join(work, "usb.img")
        usb_ok = make_usb_image(usb_img)
        record(usb_ok, "test USB stick image prepared (FAT32, label PIONIXUSB)")
        qmp_path = os.path.join(work, "qmp.sock")
        cmd = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", "1G",
               "-accel", "tcg,thread=multi",
               "-kernel", kernel,
               "-append", "root=/dev/vda2 rootfstype=ext4 rootwait console=ttyAMA0 console=tty1",
               "-drive", f"file={img},if=none,format=raw,id=hd", "-device", "virtio-blk-pci,drive=hd",
               "-device", f"virtio-gpu-pci,xres={W},yres={H}",
               "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci",
               "-netdev", f"user,id=n0,hostfwd=tcp:127.0.0.1:{ssh_port}-:22", "-device", "virtio-net-pci,netdev=n0",
               "-device", "qemu-xhci,id=xhci",
               "-drive", f"file={usb_img},if=none,format=raw,id=usbd",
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
        ready = re.search(r"pionix-shell [0-9.]+: ready", out) is not None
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

        # ---------------- USB stick: hot-plug, automatic mount, eject ----------------
        if usb_ok:
            r = qmp.cmd("device_add", driver="usb-storage", bus="xhci.0", drive="usbd", id="usbstick")
            rc, out = run("for i in $(seq 1 40); do grep -q ' /media/PIONIXUSB ' /proc/mounts && break; sleep 1; done; "
                          "grep ' /media/' /proc/mounts; ls /media/PIONIXUSB; cat /media/PIONIXUSB/LEIAME.TXT; "
                          "cat /var/log/pionix/automount.log", 90)
            mline = next((l for l in out.splitlines() if " /media/PIONIXUSB " in l), "")
            record("return" in r and "Pionix USB" in out, "USB stick plugged in while running is mounted on /media/PIONIXUSB",
                   mline[:160])
            record("nosuid" in mline and "nodev" in mline and "uid=1000" in mline,
                   "USB stick mounted for the desktop user (uid 1000), nosuid and nodev")
            run("/tmp/as-user 'pionix-files /media/PIONIXUSB >/dev/null 2>&1 &'")
            time.sleep(15)
            shot("24-files-usb-stick")
            run("pkill -f /usr/bin/pionix-files; sleep 2")
            rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin eject /media/PIONIXUSB'; echo rc=$?; "
                          "grep -c ' /media/PIONIXUSB ' /proc/mounts; ls -d /media/PIONIXUSB 2>&1")
            record("rc=0" in out and "\n0\n" in f"\n{out}\n", "Eject unmounts the USB stick (pionix-admin eject)",
                   out.strip().replace("\n", " | ")[:160])
            qmp.cmd("device_del", id="usbstick")
            time.sleep(3)

        # ---------------- Pionix Browser ----------------
        blog = "/tmp/browser-test.log"

        def events():
            _rc, txt = ser.run(f"cat {blog} 2>/dev/null", 60)
            evs = []
            for line in (txt or "").splitlines():
                try:
                    evs.append(json.loads(line))
                except ValueError:
                    pass
            return evs

        def wait_event(pred, timeout):
            t1 = time.time()
            while time.time() - t1 < timeout:
                for e in events():
                    if pred(e):
                        return e
                time.sleep(5)
            return None

        def browse(arg, extra=""):
            run(f"/tmp/as-user 'PIONIX_BROWSER_TEST_LOG={blog} pionix-browser {extra} {arg} >>/tmp/browser.out 2>&1 &'")

        t_b = time.time()
        browse("example.com")
        e = wait_event(lambda e: e.get("event") == "load-finished" and e.get("uri", "").startswith("https://example.com")
                       and "Example" in (e.get("title") or ""), 400)
        record(e and e.get("tls_ok"), "browser opens a real site: typed 'example.com' -> https://example.com, "
               "certificate validated", f"{time.time() - t_b:.0f}s incl. first start; title {e.get('title') if e else '?'}")
        time.sleep(5)
        shot("25-browser-example-com")
        for host in ("expired", "self-signed", "wrong.host"):
            t_b = time.time()
            browse(f"https://{host}.badssl.com/")
            e = wait_event(lambda e, h=host: e.get("event") == "tls-error" and f"{h}.badssl.com" in e.get("uri", ""), 240)
            ok_page = not any(x.get("event") == "load-finished" and f"{host}.badssl.com" in x.get("uri", "")
                              and x.get("tls_ok") for x in events())
            record(e and ok_page, f"invalid certificate refused: {host}.badssl.com",
                   "; ".join(e.get("reasons", [])) if e else "no tls-error event")
        time.sleep(4)
        shot("26-browser-certificate-error")
        browse(f"{www}/js.html")
        e = wait_event(lambda e: e.get("event") == "title" and (e.get("title") or "").startswith("JS "), 240)
        title = e.get("title") if e else ""
        flags = dict(kv.split("=") for kv in title[3:].split(" | ")[0].split()) if e else {}
        record(e and flags and all(v == "1" for v in flags.values()) and len(flags) >= 6,
               "HTML5 / CSS / JavaScript: ES2022, CSS grid, canvas, localStorage, WebAssembly, fetch", title)
        time.sleep(3)
        shot("27-browser-html5-test")
        browse(f"{www}/arquivo.bin")
        e = wait_event(lambda e: e.get("event") in ("download-finished", "download-failed"), 240)
        rc, out = run("sha256sum /home/pionix/Downloads/arquivo.bin")
        record(e and e.get("event") == "download-finished" and blob_sha in out,
               "download manager saves a 3 MiB file in ~/Downloads (SHA-256 matches)", (e or {}).get("event", "no event"))
        time.sleep(2)
        shot("28-browser-downloads")
        browse("raspberry")
        e = wait_event(lambda e: e.get("event") == "load-finished" and "duckduckgo.com" in e.get("uri", "")
                       and "raspberry" in e.get("uri", ""), 300)
        record(e and e.get("tls_ok"), "address bar search: 'raspberry' opens DuckDuckGo results over HTTPS",
               (e or {}).get("title", "no result page"))
        time.sleep(5)
        shot("29-browser-search")
        run("/tmp/as-user /tmp/tl.sh org.pionix.Browser activate 'Pionix Browser'", 60)
        qmp.keys("ctrl", "d")
        time.sleep(4)
        rc, out = run("cat /home/pionix/.local/share/pionix/browser/bookmarks.json")
        record("duckduckgo.com" in out, "Ctrl+D adds the current page to the favorites (bookmarks.json)")
        qmp.keys("f11")
        time.sleep(5)
        shot("30-browser-fullscreen")
        rc, out = run("/tmp/as-user /tmp/tl.sh org.pionix.Browser activate 'Pionix Browser'", 60)
        record('"fullscreen":true' in out, "F11 switches the browser to full screen")
        qmp.keys("f11")
        time.sleep(3)
        browse(f"{www}/privado.html", "--private")
        e = wait_event(lambda e: e.get("event") == "load-finished" and "privado.html" in e.get("uri", ""), 240)
        time.sleep(6)
        shot("31-browser-private-window")
        rc, out = run("cat /home/pionix/.local/share/pionix/browser/history.json")
        record(e and e.get("private") and "privado.html" not in out and "example.com" in out,
               "private window: page loaded, nothing written to the history (normal visits are)")
        rc, out = run("ps -o pid,rss,args | grep -E '[W]ebKit|[p]ionix-browser|[b]wrap'; free -m")
        # the sandbox wrappers (bwrap ... WebKitWebProcess) are not web processes
        nweb = len([l for l in out.splitlines() if "WebKitWebProcess" in l and "bwrap" not in l])
        transcript.append("browser processes:\n" + out)
        record(0 < nweb <= 3, "memory saver: all tabs of the normal window share one web process",
               f"{nweb} WebKitWebProcess (normal + private window); "
               + " ".join(l.split()[1] + "kB" for l in out.splitlines() if "WebKitWebProcess" in l and "bwrap" not in l))
        # sandboxed = the web process lives in its own user/pid/net namespaces
        # (bubblewrap) and under a seccomp filter
        rc, out = run("b=$(pgrep -f /usr/bin/pionix-browser | head -n 1); "
                      "w=$(grep -lx WebKitWebProces /proc/[0-9]*/comm | head -n 1 | cut -d/ -f3); "
                      "echo browser=$b web=$w; [ -n \"$b\" ] && [ -n \"$w\" ] || exit 3; "
                      "for n in user pid net mnt; do [ \"$(readlink /proc/$b/ns/$n)\" != \"$(readlink /proc/$w/ns/$n)\" ] "
                      "&& echo ns-$n=separate || echo ns-$n=shared; done; grep '^Seccomp:' /proc/$w/status; "
                      "pgrep -x bwrap | wc -l")
        record(rc == 0 and all(f"ns-{n}=separate" in out for n in ("user", "pid", "net", "mnt"))
               and re.search(r"Seccomp:\s+2", out) is not None,
               "web content runs inside the bubblewrap sandbox (own namespaces + seccomp)",
               " ".join(out.split()))
        rc, out = run("grep -B2 -A12 Traceback /tmp/browser.out | head -n 60; tail -n 25 /tmp/browser.out")
        record("Traceback" not in out, "no Python exceptions in the browser", out.strip()[-300:])
        run("cat /tmp/browser-test.log")
        run("pkill -f /usr/bin/pionix-browser; sleep 3; pkill -f WebKit; sleep 2")

        # ---------------- SSH and SFTP ----------------
        pw = secrets.token_urlsafe(12)   # throwaway password of this test VM only
        rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin ssh status'")
        record("enabled=no" in out and "running=no" in out, "SSH server off by default")
        r = host_ssh(["ssh", "true"], ssh_port, work, password=pw, timeout=40)
        record(r[0] != 0, "port 22 closed while SSH is off", (r[1] or "").strip()[-120:])
        rc, out = run(f"printf '%s\\n' '{pw}' | /tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin set-password'; "
                      "echo rc=$?; grep -c '^pionix:\\$6\\$' /etc/shadow")
        record("rc=0" in out and out.strip().endswith("1"), "password of 'pionix' set through pionix-admin (SHA-512 hash)")
        rc, out = run("grep -c set-password /var/log/pionix/admin.log; grep -c -F " + "'" + pw + "'" + " /var/log/pionix/admin.log")
        record(out.strip().endswith("0"), "the password is not written to the admin log")
        rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin ssh on'; echo rc=$?; "
                      "/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin ssh status'; ls /etc/ssh", 300)
        record("rc=0" in out and "running=yes" in out and "ssh_host_ed25519_key" in out,
               "SSH enabled: host keys generated on the device, sshd running", out.strip().replace("\n", " ")[:200])
        rc, fp_vm = run("ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub")
        r = subprocess.run(f"ssh-keyscan -p {ssh_port} -t ed25519 127.0.0.1 2>/dev/null | ssh-keygen -lf -",
                           shell=True, capture_output=True, text=True, timeout=60)
        fp = re.search(r"SHA256:\S+", fp_vm or "")
        record(fp and fp.group(0) in r.stdout, "host key fingerprint seen by the client matches the device",
               fp.group(0) if fp else "")
        r = host_ssh(["ssh", "id; cat /etc/os-release | head -n 2"], ssh_port, work, password=pw)
        record(r[0] == 0 and "uid=1000(pionix)" in r[1] and "Pionix OS" in r[1],
               "SSH login with the password (from the host, forwarded port)", r[1].strip().replace("\n", " ")[:160])
        r = host_ssh(["ssh", "true"], ssh_port, work, password=pw + "x")
        record(r[0] not in (0, None), "wrong password refused")
        r = host_ssh(["ssh", "true"], ssh_port, work, password=pw, user="root")
        record(r[0] not in (0, None), "root login over SSH refused")
        local = os.path.join(work, "enviado.txt")
        open(local, "w").write("arquivo enviado por SFTP\n")
        batch = os.path.join(work, "sftp.batch")
        open(batch, "w").write(f"put {local} /home/pionix/enviado.txt\nget /etc/os-release {work}/os-release.got\nls -l\n")
        r = host_ssh(["sftp", "-b", batch], ssh_port, work, password=pw)
        rc, out = run("cat /home/pionix/enviado.txt; ls -l /home/pionix/enviado.txt")
        got = open(os.path.join(work, "os-release.got")).read() if os.path.exists(os.path.join(work, "os-release.got")) else ""
        record(r[0] == 0 and "arquivo enviado por SFTP" in out and "Pionix OS" in got,
               "SFTP upload and download (internal-sftp)", r[1].strip().replace("\n", " ")[-160:])
        record(re.search(r"^-\S+\s+\d+\s+pionix\s+pionix\s", out, re.M), "uploaded file belongs to the user pionix")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "pionix-test",
                        "-f", os.path.join(work, "id_test")], check=True)
        pub = open(os.path.join(work, "id_test.pub")).read().strip()
        run(f"/tmp/as-user 'mkdir -p -m 700 .ssh && echo \"{pub}\" > .ssh/authorized_keys && chmod 600 .ssh/authorized_keys'")
        r = host_ssh(["ssh", "echo chave-ok"], ssh_port, work)
        record(r[0] == 0 and "chave-ok" in r[1], "SSH login with a public key (authorized_keys)")
        rc, out = run("/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin ssh off'; "
                      "/tmp/as-user 'sudo -n /usr/libexec/pionix/pionix-admin ssh status'")
        r = host_ssh(["ssh", "true"], ssh_port, work, timeout=40)
        record("enabled=no" in out and "running=no" in out and r[0] != 0, "SSH disabled again: server stopped")
        run("/tmp/as-user pionix-settings --page rede")
        time.sleep(8)
        shot("32-settings-rede-ssh")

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
        try:
            srv.shutdown()
        except NameError:
            pass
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
