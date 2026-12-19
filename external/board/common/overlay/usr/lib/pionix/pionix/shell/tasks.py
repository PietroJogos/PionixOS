# SPDX-License-Identifier: MIT
"""Open-window list, via the pionix-toplevel helper
(wlr-foreign-toplevel-management -> JSON lines on stdout, commands on stdin)."""

import json
import sys

from gi.repository import Gio, GLib

HELPER = "/usr/libexec/pionix/pionix-toplevel"


class Toplevels:
    def __init__(self, on_change):
        self.on_change = on_change
        self.windows = {}      # id -> dict
        self.order = []        # ids in opening order
        self.proc = None
        self.stdin = None
        self.stopping = False
        self.failures = 0
        self.start()

    def start(self):
        try:
            self.proc = Gio.Subprocess.new(
                [HELPER], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        except GLib.Error as exc:
            print(f"pionix-shell: cannot start {HELPER}: {exc.message}", file=sys.stderr)
            return
        self.stdin = self.proc.get_stdin_pipe()
        self.reader = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        self.reader.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line)
        self.proc.wait_async(None, self._exited)

    def _exited(self, proc, res):
        try:
            proc.wait_finish(res)
        except GLib.Error:
            pass
        self.windows.clear()
        self.order.clear()
        self.on_change()
        if not self.stopping and self.failures < 20:
            self.failures += 1
            GLib.timeout_add_seconds(2, lambda: self.start() and False)

    def _line(self, stream, res):
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            return
        if line is None:
            return
        self._handle(line)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line)

    def _handle(self, line):
        try:
            ev = json.loads(line)
        except ValueError:
            return
        wid = ev.get("id")
        kind = ev.get("ev")
        if kind == "new":
            self.windows[wid] = {"id": wid, "title": "", "app_id": "", "activated": False,
                                 "minimized": False, "maximized": False, "fullscreen": False}
            self.order.append(wid)
        elif wid not in self.windows:
            return
        elif kind == "title":
            self.windows[wid]["title"] = ev.get("v", "")
        elif kind == "app_id":
            self.windows[wid]["app_id"] = ev.get("v", "")
        elif kind == "state":
            for k in ("activated", "minimized", "maximized", "fullscreen"):
                self.windows[wid][k] = bool(ev.get(k))
        elif kind == "done":
            self.failures = 0
            self.on_change()
        elif kind == "closed":
            self.windows.pop(wid, None)
            if wid in self.order:
                self.order.remove(wid)
            self.on_change()

    def list(self):
        return [self.windows[i] for i in self.order if i in self.windows]

    def command(self, cmd, wid):
        if self.stdin is None:
            return
        try:
            self.stdin.write_all(f"{cmd} {wid}\n".encode(), None)
            self.stdin.flush(None)
        except GLib.Error:
            pass

    def toggle(self, wid):
        w = self.windows.get(wid)
        if not w:
            return
        if w["activated"] and not w["minimized"]:
            self.command("minimize", wid)
        else:
            if w["minimized"]:
                self.command("unminimize", wid)
            self.command("activate", wid)

    def stop(self):
        self.stopping = True
        if self.proc:
            self.proc.force_exit()
