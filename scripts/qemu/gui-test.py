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
0.0.4 adds: the sound server (PulseAudio) with a QEMU USB sound card whose
output is recorded to a WAV file on the host and checked for sound (system
chime, ALSA program, web page <audio>), output list / volume / mute through
pionix-volume, the labwc window animations (their log), the Task Manager and
Device Manager (text reports, windows, ending a task, USB hot-plug refresh),
the memory settings (zram, multi-gen LRU, OOM priorities) and the browser's
video limits (H.264 preferred, 480p on a 1 GB board).

What is NOT exercised: the VideoCore IV GPU (Mesa vc4), real HDMI timings and
EDID, Wi-Fi/Bluetooth radios, the Pi's own audio hardware (3.5 mm jack, HDMI
audio), hardware video decoding, the Raspberry Pi firmware.
"""
import base64
import functools
import hashlib
import http.server
import io
import json
import secrets
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import struct
import threading
import time
import wave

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


def push_file(ser, path, content, mode="0755", tries=4):
    """Copy a text file into the guest through the serial console.

    In chunks (a console line is limited to 4095 characters), then checked
    with SHA-256 and sent again if the console lost characters (seen while
    the guest is busy booting)."""
    data = content.encode()
    want = hashlib.sha256(data).hexdigest()
    b64 = base64.b64encode(data).decode()
    for _attempt in range(tries):
        ser.run(f"rm -f {path}.b64 {path}")
        for i in range(0, len(b64), 800):
            ser.run(f"printf %s '{b64[i:i + 800]}' >> {path}.b64")
            time.sleep(0.05)
        ser.run(f"python3 -c \"import base64,sys;open(sys.argv[2],'wb').write(base64.b64decode(open(sys.argv[1]).read()))\""
                f" {path}.b64 {path}; rm -f {path}.b64; chmod {mode} {path}")
        _rc, out = ser.run(f"sha256sum {path}")
        if out and want in out:
            return True
        time.sleep(2)
    return False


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
const ms = window.MediaSource;
const mse = (t) => ms ? (MediaSource.isTypeSupported(t) ? "yes" : "no") : "nomse";
const limits = {mse_h264: mse('video/mp4; codecs="avc1.42E01E"'), mse_vp9: mse('video/webm; codecs="vp9"'),
                mse_480: mse('video/mp4; codecs="avc1.4d401e"; width=854; height=480; framerate=30'),
                mse_1080: mse('video/mp4; codecs="avc1.640028"; width=1920; height=1080; framerate=30')};
function done() {
  document.title = "JS " + Object.entries(r).map(([k, x]) => k + "=" + (x ? 1 : 0)).join(" ") +
                   " | " + Object.entries(codecs).map(([k, x]) => k + ":" + (x || "no")).join(" ") +
                   " | " + Object.entries(limits).map(([k, x]) => k + ":" + x).join(" ");
}
fetch("/dados.json").then(x => x.json()).then(j => { r.fetch = j.ok === true; done(); })
                    .catch(() => { r.fetch = false; done(); });
</script></body></html>
"""


AUDIO_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>audio carregando</title></head><body>
<h1>Teste de som do Pionix Browser</h1><audio id="a" src="tone-long.wav" autoplay controls></audio>
<button id="b" style="display:block;width:90vw;height:60vh;font-size:40px">Tocar</button><script>
const a = document.getElementById("a");
// audible autoplay needs a user gesture (WebKit's default policy, as in other
// browsers): the test clicks this button like a user would
document.getElementById("b").addEventListener("click", () => {
  a.play().then(() => { document.title = "AUDIO playing"; }).catch((e) => { document.title = "AUDIO click-blocked " + e.name; });
});
a.addEventListener("playing", () => { document.title = "AUDIO playing"; });
a.addEventListener("error", () => { document.title = "AUDIO error " + (a.error ? a.error.code : "?"); });
setTimeout(() => { if (document.title.indexOf("AUDIO") !== 0) {
  a.play().then(() => { document.title = "AUDIO playing"; }).catch((e) => { document.title = "AUDIO blocked " + e.name; }); } }, 3000);
</script></body></html>
"""


def tone_wav(path, freq=660, seconds=2.0, rate=48000):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        import math
        for i in range(int(rate * seconds)):
            v = int(9000 * math.sin(2 * math.pi * freq * i / rate))
            frames += struct.pack("<hh", v, v)
        w.writeframes(bytes(frames))


def wav_loudness(path):
    """(seconds of audio, seconds that are not silence) of a 16-bit WAV
    recorded by QEMU's wav audio backend."""
    try:
        with wave.open(path, "rb") as w:
            ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            data = w.readframes(n)
    except (OSError, EOFError, wave.Error):
        return 0.0, 0.0
    if sw != 2 or not rate:
        return 0.0, 0.0
    if n == 0:
        # QEMU writes the WAV sizes when it exits; if it was killed, read the
        # samples after the 44-byte header directly
        with open(path, "rb") as f:
            data = f.read()[44:]
        n = len(data) // (ch * 2)
    block = rate // 10
    loud = 0
    step = ch * 2
    for b in range(0, n, block):
        chunk = data[b * step:(b + block) * step]
        if not chunk:
            break
        peak = max(abs(x) for x in struct.unpack(f"<{len(chunk) // 2}h", chunk[:len(chunk) // 2 * 2]))
        if peak > 300:
            loud += 1
    return n / rate, loud / 10.0


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files with single-range support ("Range: bytes=a-b"), as real web
    servers have: WebKit's media loader asks for ranges and rejects a 200 reply
    to a range request ("AUDIO error 4", MEDIA_ERR_SRC_NOT_SUPPORTED)."""

    def log_message(self, *args):
        pass

    def send_head(self):
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "").strip())
        path = self.translate_path(self.path)
        if not m or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        start = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2) or 0))
        end = int(m.group(2)) if m.group(1) and m.group(2) else size - 1
        end = min(end, size - 1)
        if start >= size or start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        with open(path, "rb") as f:
            f.seek(start)
            part = f.read(end - start + 1)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(len(part)))
        self.end_headers()
        return io.BytesIO(part)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()


def start_web_server(root):
    """Local test site, reached from the guest as http://10.0.2.2:<port>/."""
    os.makedirs(root, exist_ok=True)
    open(os.path.join(root, "som.html"), "w", encoding="utf-8").write(AUDIO_PAGE)
    tone_wav(os.path.join(root, "tone.wav"))
    # the page plays 15 s without "loop" (a looping <audio> requests the file
    # again; the test server answers Range requests, see RangeHandler)
    tone_wav(os.path.join(root, "tone-long.wav"), seconds=15.0)
    open(os.path.join(root, "js.html"), "w", encoding="utf-8").write(JS_PAGE)
    open(os.path.join(root, "dados.json"), "w").write('{"ok": true}')
    open(os.path.join(root, "privado.html"), "w").write(
        "<!DOCTYPE html><title>Pagina privada de teste</title><p>Esta visita nao pode ir para o historico.</p>")
    blob = os.urandom(3 * 1024 * 1024 + 123)
    open(os.path.join(root, "arquivo.bin"), "wb").write(blob)
    handler = functools.partial(RangeHandler, directory=root)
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
               # USB sound card; what the guest plays is recorded to a WAV file
               "-audiodev", f"wav,id=snd0,path={os.path.join(work, 'audio.wav')}",
               "-device", "usb-audio,audiodev=snd0,bus=xhci.0",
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

        # ---------------- window animations (labwc + Pionix module) ----------------
        # QEMU renders with pixman, where "auto" turns animations off: force
        # "full" and a log file for this test, then reload labwc's configuration
        run("/tmp/as-user 'cat ~/.config/labwc/pionix-animations'")
        run("printf 'mode=full\\nspeed=1.0\\nlog=/tmp/pionix-anim.log\\n' > /home/pionix/.config/labwc/pionix-animations")
        run("kill -HUP $(pgrep -x labwc)")
        time.sleep(3)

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
        run("/tmp/as-user 'pionix-editor >/dev/null 2>&1 &'")
        time.sleep(12)
        shot("16b-editor-opened-animation")
        run("/tmp/as-user /tmp/tl.sh org.pionix.Editor close", 60)
        time.sleep(4)
        rc, out = run("cat /tmp/pionix-anim.log")
        kinds = set(re.findall(r" done (open|close|minimize|unminimize|maximize) ", out))
        record(re.search(r"reconfigure mode=full", out), "labwc loads the Pionix animation settings (mode=full)")
        record({"maximize", "minimize", "unminimize"} <= kinds,
               "window animations ran: maximize, minimize, restore", ", ".join(sorted(kinds)))
        record({"open", "close"} <= kinds, "window animations ran: open and close (Editor)", ", ".join(sorted(kinds)))
        frames = [int(x) for x in re.findall(r" done \w+ app_id=\S* frames=(\d+)", out)]
        record(frames and min(frames) >= 2, "animations drew several frames each (pixman, emulated CPU)",
               f"frames per animation: {frames}")
        run("/tmp/as-user 'pionix-config apply' >/dev/null 2>&1")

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
        parts = title.split(" | ")
        lim = dict(kv.split(":", 1) for kv in parts[2].split()) if len(parts) > 2 else {}
        record(lim.get("mse_h264") == "yes" and lim.get("mse_vp9") == "no" and lim.get("mse_480") == "yes"
               and lim.get("mse_1080") == "no",
               "video limits on a 1 GB board: H.264 offered, VP9 not, up to 480p (Media Source)", " ".join(parts[2:]))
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

        # ---------------- sound server and USB sound card ----------------
        # BusyBox pgrep has no -u: the owner is checked with ps; pactl output in English
        rc, out = run("ps -o user,comm | grep -q '^pionix *pulseaudio$' && /tmp/as-user 'LC_ALL=C pactl info'")
        record(rc == 0 and "Server Name: pulseaudio" in out, "sound server (PulseAudio) running in the session",
               next((l for l in out.splitlines() if l.startswith("Default Sink")), ""))
        rc, out = run("/tmp/as-user 'pactl list sinks short'; /tmp/as-user 'pionix-volume list'")
        record("usb" in out.lower(), "USB sound card detected as an output (QEMU usb-audio)", out.strip()[:300])
        sinks = [l.split("\t")[1] for l in out.splitlines() if l[:1].isdigit() and "\t" in l]
        record(len(sinks) == len(set(x.rsplit(".", 1)[0] if x[-2:-1] == "." else x for x in sinks)) and len(sinks) >= 1,
               "each sound card appears once (no duplicated outputs)", " ".join(sinks)[:300])
        rc, out = run("/tmp/as-user 'pionix-volume set 40; pactl get-sink-volume @DEFAULT_SINK@'")
        record(re.search(r"\b40%", out), "volume set to 40 % through pionix-volume", out.strip()[-120:])
        rc, out = run("/tmp/as-user 'pionix-volume mute; LC_ALL=C pactl get-sink-mute @DEFAULT_SINK@; "
                      "pionix-volume mute; LC_ALL=C pactl get-sink-mute @DEFAULT_SINK@'")
        record("Mute: yes" in out and out.strip().endswith("Mute: no"), "mute and unmute", out.strip()[-80:])
        run("/tmp/as-user 'pionix-volume set 80'")
        rc, out = run("/tmp/as-user 'pionix-volume test'; sleep 3")
        record(rc == 0, "test sound played (Configurações > Som > Testar som)")
        tone = base64.b64encode(open(os.path.join(work, "www", "tone.wav"), "rb").read()).decode()
        push_file(ser, "/tmp/tone.b64", tone, "0644")
        run("base64 -d /tmp/tone.b64 > /tmp/tone.wav && chmod 644 /tmp/tone.wav")
        run("/tmp/as-user 'aplay -q /tmp/tone.wav >/dev/null 2>&1 &'")
        rc, out = run("sleep 1; /tmp/as-user 'LC_ALL=C pactl list sink-inputs' | grep -E 'application.name|media.name'; sleep 2")
        record("ALSA" in out or "aplay" in out, "an ALSA program (aplay) plays through the sound server", out.strip()[:200])
        mark_audio = time.time()
        browse(f"{www}/som.html")
        e = wait_event(lambda e: e.get("event") == "title" and (e.get("title") or "").startswith("AUDIO"), 240)
        if e and e.get("title") != "AUDIO playing":
            # blocked autoplay (expected without a gesture): click "Tocar"
            qmp.click(640, 450)
            e = wait_event(lambda e: e.get("event") == "title" and (e.get("title") or "") in
                           ("AUDIO playing",) or (e.get("title") or "").startswith("AUDIO click"), 60)
        time.sleep(6)
        rc, out = run("/tmp/as-user 'LC_ALL=C pactl list sink-inputs' | grep -E 'application.name|media.role|Corked|Sink:'")
        record(e and e.get("title") == "AUDIO playing" and "Corked: no" in out,
               "web page <audio> plays through the sound server (Pionix Browser)",
               ((e or {}).get("title") or "no title event") + " | " + " ".join(out.split())[:200])
        shot("33-browser-audio")
        run("/tmp/as-user /tmp/tl.sh org.pionix.Browser close", 60)
        run("pkill -f pionix-browser; sleep 2")
        transcript.append(f"browser audio test started {mark_audio - t0:.0f}s after power-on")
        run("/tmp/as-user pionix-settings --page audio")
        time.sleep(8)
        shot("34-settings-audio-outputs")

        # ---------------- memory settings ----------------
        rc, out = run("cat /sys/block/zram0/comp_algorithm /sys/block/zram0/disksize /proc/swaps "
                      "/sys/kernel/mm/lru_gen/enabled /sys/kernel/mm/lru_gen/min_ttl_ms /proc/sys/vm/watermark_scale_factor")
        record("[zstd]" in out, "zram uses zstd on a 1 GB board", out.split()[0] if out else "")
        record(re.search(r"^1000$", out, re.M) is not None, "multi-gen LRU thrashing protection (min_ttl_ms=1000)")
        # by /proc/PID/comm (what pionix-memguard matches): BusyBox pgrep -x
        # compares argv[0], which is python3 for the shell
        rc, out = run("for p in labwc pionix-shell; do for d in /proc/[0-9]*; do "
                      "[ \"$(cat $d/comm 2>/dev/null)\" = \"$p\" ] && { echo \"$p $(cat $d/oom_score_adj)\"; break; }; "
                      "done; done; "
                      "pgrep -f pionix-memguard")
        record(re.search(r"labwc -800", out) and re.search(r"pionix-shell -800", out),
               "desktop protected from the OOM killer (oom_score_adj -800)", " ".join(out.split()))

        # ---------------- Task Manager and Device Manager ----------------
        rc, out = run("/tmp/as-user 'pionix-taskmgr --list'", 60)
        transcript.append(out)
        record(re.search(r"^processes \d+", out, re.M) and "labwc  [protegido]" in out and "mem_used" in out,
               "Task Manager report: memory, CPU, processes (labwc protected)", out.splitlines()[0] if out else "")
        rc, out = run("/tmp/as-user 'pionix-devmgr --list'", 90)
        transcript.append(out)
        cats = re.findall(r"^== (.+)$", out, re.M)
        record(len(cats) >= 12, "Device Manager report: categories", ", ".join(cats))
        hdr = "== Áudio" if "== Áudio" in out else "== Audio"  # Portuguese or English session
        audio_sec = out.split(hdr)[-1].split("\n== ")[0] if hdr in out else ""
        record("USB " in audio_sec, "Device Manager lists the USB sound card under Áudio", " ".join(audio_sec.split())[:200])
        run("/tmp/as-user 'pionix-taskmgr >/dev/null 2>&1 &'")
        time.sleep(15)
        shot("35-taskmgr-processes")
        run("/tmp/as-user 'sleep 600 &'")
        qmp.keys("ctrl", "f")
        time.sleep(1)
        qmp.type("sleep")
        time.sleep(5)
        qmp.keys("tab")
        time.sleep(1)
        qmp.keys("down")
        time.sleep(1)
        shot("36-taskmgr-search-sleep")
        qmp.keys("delete")
        time.sleep(4)
        rc, out = run("pgrep -u pionix -x sleep | wc -l")
        record(out.strip().endswith("0"), "Task Manager ends a selected process (search 'sleep' + Delete)",
               f"sleep processes left: {out.strip()[-3:]}")
        run("/tmp/as-user /tmp/tl.sh org.pionix.TaskManager close", 60)
        run("/tmp/as-user 'PIONIX_DEVMGR_LOG=/tmp/devmgr.log pionix-devmgr >/dev/null 2>&1 &'")
        time.sleep(15)
        shot("37-devmgr")
        qmp.cmd("device_add", driver="usb-mouse", bus="xhci.0", id="mouse2")
        time.sleep(8)
        rc, out = run("cat /tmp/devmgr.log")
        counts = [int(x) for x in re.findall(r"rebuild n=(\d+)", out)]
        record(len(counts) >= 2 and counts[-1] > counts[0], "Device Manager updates itself on USB hot-plug (udev)",
               f"devices per refresh: {counts}")
        shot("38-devmgr-after-hotplug")
        qmp.cmd("device_del", id="mouse2")
        time.sleep(3)
        run("/tmp/as-user /tmp/tl.sh org.pionix.DeviceManager close", 60)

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
        wav = os.path.join(work, "audio.wav")
        if os.path.exists(wav):
            total_s, loud_s = wav_loudness(wav)
            RESULTS.append((loud_s >= 2.0, "sound reached the USB sound card (QEMU recording, not silence)",
                            f"{loud_s:.1f} s with sound out of {total_s:.0f} s recorded"))
            shutil.copyfile(wav, prefix + "-audio.wav")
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
