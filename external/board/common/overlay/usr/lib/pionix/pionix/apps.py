# SPDX-License-Identifier: MIT
"""Application entries (.desktop files) for the menu, search and taskbar."""

import os
import re
import shlex

from . import util

APP_DIRS = ["/usr/share/applications", "/usr/local/share/applications",
            os.path.expanduser("~/.local/share/applications")]
FIELD_CODE = re.compile(r"%[fFuUdDnNickvm]")

CATEGORY_ORDER = ["Pionix", "System", "Utility", "Development", "Settings", "Other"]


class App:
    def __init__(self, path, lang):
        self.path = path
        self.id = os.path.basename(path)[:-len(".desktop")]
        self.fields = {}
        self._parse(path)
        f = self.fields
        loc = lambda k: f.get(f"{k}[{lang}]") or f.get(f"{k}[{lang.split('_')[0]}]") or f.get(k, "")  # noqa: E731
        self.name = loc("Name") or self.id
        self.generic = loc("GenericName")
        self.comment = loc("Comment")
        self.keywords = [k for k in (loc("Keywords") + ";" + f.get("Keywords", "")).split(";") if k]
        self.icon = f.get("Icon", "")
        self.exec = f.get("Exec", "")
        self.terminal = f.get("Terminal", "false").lower() == "true"
        self.categories = [c for c in f.get("Categories", "").split(";") if c]
        self.wm_class = f.get("StartupWMClass", "")
        self.hidden = (f.get("NoDisplay", "false").lower() == "true"
                       or f.get("Hidden", "false").lower() == "true"
                       or f.get("Type", "Application") != "Application")
        self.favorite = f.get("X-Pionix-Favorite", "false").lower() == "true"
        self.desktop_icon = f.get("X-Pionix-Desktop", "false").lower() == "true"
        try:
            self.order = int(f.get("X-Pionix-Order", "50"))
        except ValueError:
            self.order = 50

    def _parse(self, path):
        section = None
        for line in util.read_text(path).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                section = line
                continue
            if section != "[Desktop Entry]" or "=" not in line:
                continue
            k, v = line.split("=", 1)
            self.fields.setdefault(k.strip(), v.strip())

    @property
    def category(self):
        for c in CATEGORY_ORDER:
            if c in self.categories:
                return c
        return "Other"

    def matches(self, query):
        q = query.lower().strip()
        if not q:
            return True
        hay = " ".join([self.name, self.generic, self.comment, self.id, *self.keywords]).lower()
        return all(word in hay for word in q.split())

    def command(self):
        cmd = FIELD_CODE.sub("", self.exec).replace("%%", "%").strip()
        try:
            args = shlex.split(cmd)
        except ValueError:
            args = cmd.split()
        if self.terminal:
            args = ["foot", *args]
        return args

    def launch(self):
        return util.spawn(self.command())


def load_apps(lang="pt_BR"):
    found = {}
    for d in APP_DIRS:
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if n.endswith(".desktop"):
                found[n] = os.path.join(d, n)  # later dirs override earlier ones
    apps = [App(p, lang) for p in found.values()]
    apps = [a for a in apps if not a.hidden]
    apps.sort(key=lambda a: (a.order, a.name.lower()))
    return apps


def icon_for_app_id(apps, app_id):
    """Map a Wayland app_id to a .desktop icon (exact id, wm class, then prefix)."""
    if not app_id:
        return None
    low = app_id.lower()
    for a in apps:
        if a.id.lower() == low or a.wm_class.lower() == low:
            return a
    for a in apps:
        if low in a.id.lower() or (a.command() and os.path.basename(a.command()[0]).lower() == low):
            return a
    return None
