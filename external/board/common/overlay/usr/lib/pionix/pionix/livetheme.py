# SPDX-License-Identifier: MIT
"""Live theme for Pionix applications.

GTK 3 reads ~/.config/gtk-3.0/settings.ini only at start-up and, on Wayland
without dconf/xsettings, has no channel to hear about later changes. Pionix
apps therefore watch ~/.config/pionix/settings.json themselves and re-apply
the light/dark variant and the accent colour while they run."""

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import config  # noqa: E402

_state = {"css": None, "monitor": None, "timer": 0, "callbacks": []}


def _apply():
    s = config.load()
    Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", s.get("theme") == "dark")
    screen = Gdk.Screen.get_default()
    if screen is None:
        return s
    if _state["css"] is None:
        _state["css"] = Gtk.CssProvider()
        # just above the user's gtk.css so the current accent always wins
        Gtk.StyleContext.add_provider_for_screen(screen, _state["css"],
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    _state["css"].load_from_data(config.GTK_ACCENT_CSS.format(a=config.accent(s)).encode())
    return s


def _changed(*_args):
    # settings.json is replaced atomically (several events): debounce
    if _state["timer"]:
        GLib.source_remove(_state["timer"])

    def fire():
        _state["timer"] = 0
        s = _apply()
        for cb in list(_state["callbacks"]):
            try:
                cb(s)
            except Exception:  # noqa: BLE001 - a broken callback must not stop the others
                pass
        return False
    _state["timer"] = GLib.timeout_add(250, fire)


def follow(callback=None):
    """Apply the theme now and keep following settings.json. Returns the settings."""
    if callback is not None:
        _state["callbacks"].append(callback)
    s = _apply()
    if _state["monitor"] is None:
        try:
            gfile = Gio.File.new_for_path(config.SETTINGS_FILE)
            # watch the directory: the file is renamed into place on save
            mon = gfile.get_parent().monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            mon.connect("changed", lambda m, f, o, e: _changed() if f.get_basename() == gfile.get_basename()
                        or (o is not None and o.get_basename() == gfile.get_basename()) else None)
            _state["monitor"] = mon
        except GLib.Error:
            pass
    return s
