# SPDX-License-Identifier: MIT
"""Pionix Browser: persistent data (preferences, history, favorites, session).

Everything is plain JSON under the user's XDG folders, written atomically
(temporary file + rename) so a power cut cannot leave a half-written file:
    ~/.config/pionix/browser.json          preferences
    ~/.local/share/pionix/browser/         history.json, bookmarks.json,
                                           session.json, website data (WebKit)
    ~/.cache/pionix/browser/               WebKit HTTP/media cache
Private windows never write any of these.
"""

import json
import os
import time

from gi.repository import GLib

HOME = os.path.expanduser("~")
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.join(HOME, ".config")), "pionix")
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.join(HOME, ".local", "share")),
                        "pionix", "browser")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.join(HOME, ".cache")),
                         "pionix", "browser")
PREFS_FILE = os.path.join(CONFIG_DIR, "browser.json")

HISTORY_MAX = 3000          # entries kept (oldest dropped)
SAVE_DELAY_MS = 1500        # coalesce writes

SEARCH_ENGINES = {
    # id: (label, search URL with {q}, home page)
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q={q}&kl=br-pt", "https://duckduckgo.com/"),
    "google": ("Google", "https://www.google.com/search?q={q}&hl=pt-BR", "https://www.google.com/"),
    "bing": ("Bing", "https://www.bing.com/search?q={q}&setlang=pt-br", "https://www.bing.com/"),
    "startpage": ("Startpage", "https://www.startpage.com/do/search?q={q}&language=portugues",
                  "https://www.startpage.com/"),
    "wikipedia": ("Wikipédia", "https://pt.wikipedia.org/w/index.php?search={q}", "https://pt.wikipedia.org/"),
}

DEFAULT_PREFS = {
    "search_engine": "duckduckgo",
    "homepage": "pionix:inicio",       # start page, or any URL
    "restore_session": True,
    "cookies": "no-third-party",       # all | no-third-party | none
    "tracking_prevention": True,       # WebKit Intelligent Tracking Prevention
    "https_only": True,                # upgrade http:// navigations to https://
    "javascript": True,
    "block_popups": True,
    "remember_history": True,
    "acceleration": "auto",            # auto | on | off (GPU compositing)
    "memory_saver": "auto",            # auto | on | off (share one web process, unload idle tabs)
    "video_quality": "auto",           # auto | 480 | 720 | 1080 | max (sizes offered to sites)
    "video_codecs": "auto",            # auto: H.264 (no VP9/AV1, no hardware decoder for them) | all
    "hw_video": "auto",                # auto | on | off (H.264 hardware decoder, bcm2835-codec)
    "zoom": 1.0,
    "download_dir": "",                # empty: ~/Downloads
    "ask_download": False,
}


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


class _Saver:
    """Delayed, coalesced saving to disk (keeps the UI responsive)."""

    def __init__(self, path):
        self.path = path
        self._pending = 0

    def schedule(self):
        if self._pending:
            return
        self._pending = GLib.timeout_add(SAVE_DELAY_MS, self._flush)

    def _flush(self):
        self._pending = 0
        try:
            _atomic_write(self.path, self.dump())
        except OSError as exc:
            print(f"pionix-browser: cannot save {self.path}: {exc}", flush=True)
        return False

    def flush_now(self):
        if self._pending:
            GLib.source_remove(self._pending)
        self._flush()

    def dump(self):
        raise NotImplementedError


class Prefs(_Saver):
    def __init__(self):
        super().__init__(PREFS_FILE)
        self.data = dict(DEFAULT_PREFS)
        self.data.update({k: v for k, v in _read(PREFS_FILE, {}).items() if k in DEFAULT_PREFS})
        if self.data["search_engine"] not in SEARCH_ENGINES:
            self.data["search_engine"] = "duckduckgo"

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v
        self.schedule()

    def get(self, k, default=None):
        return self.data.get(k, default)

    def dump(self):
        return self.data

    def download_dir(self):
        d = self.data.get("download_dir") or ""
        if not d or not os.path.isdir(d):
            d = os.path.join(HOME, "Downloads")
        os.makedirs(d, exist_ok=True)
        return d


class History(_Saver):
    """Visited pages, newest first: [{"uri", "title", "time", "visits"}]."""

    def __init__(self, enabled=True):
        super().__init__(os.path.join(DATA_DIR, "history.json"))
        self.enabled = enabled
        self.items = _read(self.path, []) if enabled else []

    def add(self, uri, title):
        if not self.enabled or not uri or uri.startswith(("pionix:", "about:", "data:", "blob:")):
            return
        now = int(time.time())
        for i, it in enumerate(self.items):
            if it.get("uri") == uri:
                it.update(title=title or it.get("title") or uri, time=now, visits=it.get("visits", 1) + 1)
                self.items.insert(0, self.items.pop(i))
                break
        else:
            self.items.insert(0, {"uri": uri, "title": title or uri, "time": now, "visits": 1})
            del self.items[HISTORY_MAX:]
        self.schedule()

    def set_title(self, uri, title):
        if not self.enabled or not title:
            return
        for it in self.items[:20]:
            if it.get("uri") == uri:
                if it.get("title") != title:
                    it["title"] = title
                    self.schedule()
                return

    def remove(self, uri):
        self.items = [it for it in self.items if it.get("uri") != uri]
        self.schedule()

    def clear(self):
        self.items = []
        self.schedule()

    def search(self, text, limit=12):
        t = text.lower().strip()
        out = []
        for it in self.items:
            if t in it.get("uri", "").lower() or t in it.get("title", "").lower():
                out.append(it)
                if len(out) >= limit:
                    break
        return out

    def dump(self):
        return self.items


class Bookmarks(_Saver):
    """Favorites, in user order: [{"uri", "title", "added"}]."""

    def __init__(self):
        super().__init__(os.path.join(DATA_DIR, "bookmarks.json"))
        self.items = _read(self.path, [])
        if not os.path.exists(self.path):
            self.items = [
                {"uri": "https://pt.wikipedia.org/", "title": "Wikipédia", "added": 0},
                {"uri": "https://github.com/PietroJogos/PionixOS", "title": "Pionix OS no GitHub", "added": 0},
                {"uri": "https://www.raspberrypi.com/documentation/", "title": "Documentação Raspberry Pi",
                 "added": 0},
            ]

    def has(self, uri):
        return any(b.get("uri") == uri for b in self.items)

    def toggle(self, uri, title):
        if self.has(uri):
            self.items = [b for b in self.items if b.get("uri") != uri]
            added = False
        else:
            self.items.append({"uri": uri, "title": title or uri, "added": int(time.time())})
            added = True
        self.schedule()
        return added

    def rename(self, uri, title):
        for b in self.items:
            if b.get("uri") == uri:
                b["title"] = title
        self.schedule()

    def remove(self, uri):
        self.items = [b for b in self.items if b.get("uri") != uri]
        self.schedule()

    def dump(self):
        return self.items


class Session:
    """Open tabs of the last normal window, restored on the next start."""

    path = os.path.join(DATA_DIR, "session.json")

    @classmethod
    def load(cls):
        data = _read(cls.path, {})
        tabs = [t for t in data.get("tabs", []) if isinstance(t, dict) and t.get("uri")]
        return tabs, int(data.get("current", 0))

    @classmethod
    def save(cls, tabs, current):
        try:
            _atomic_write(cls.path, {"tabs": tabs, "current": current})
        except OSError:
            pass
