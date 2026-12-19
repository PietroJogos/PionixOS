# SPDX-License-Identifier: MIT
"""Desktop surface: wallpaper (SVG rendered once and cached), desktop icons
and the right-click context menu."""

import hashlib
import os
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

from .. import config, icons, svg  # noqa: E402
from . import layer  # noqa: E402

CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "pionix")


def _hex_rgb(h):
    h = h.lstrip("#")
    try:
        return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return (0.12, 0.16, 0.2)


def render_wallpaper(path, w, h):
    """Render an SVG to exactly w x h ('cover' scaling); cached as PNG."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = hashlib.sha1(f"{path}:{st.st_mtime}:{w}x{h}".encode()).hexdigest()[:16]
    cached = os.path.join(CACHE, f"wallpaper-{key}.png")
    if os.path.exists(cached):
        try:
            return GdkPixbuf.Pixbuf.new_from_file(cached)
        except GLib.Error:
            pass
    # the wallpapers use preserveAspectRatio="xMidYMid slice": rendering at
    # exactly w x h already scales to cover and crops the centre
    pb = svg.load_any(path, w, h)
    if pb is None:
        return None
    try:
        os.makedirs(CACHE, exist_ok=True)
        for old in os.listdir(CACHE):
            if old.startswith("wallpaper-") and old != os.path.basename(cached):
                os.remove(os.path.join(CACHE, old))
        pb.savev(cached, "png", [], [])
    except (OSError, GLib.Error):
        pass
    return pb


class DesktopIcon(Gtk.EventBox):
    def __init__(self, desk, app):
        super().__init__()
        self.desk, self.app = desk, app
        self.set_visible_window(False)
        self.get_style_context().add_class("px-desktop-icon")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_size_request(92, -1)
        box.pack_start(icons.app_image(app.icon, 48), False, False, 0)
        lbl = Gtk.Label(label=app.name, justify=Gtk.Justification.CENTER)
        lbl.set_line_wrap(True)
        lbl.set_max_width_chars(12)
        lbl.set_lines(2)
        box.pack_start(lbl, False, False, 0)
        self.add(box)
        self.set_tooltip_text(app.comment or app.name)
        self.connect("button-press-event", self._press)

    def _press(self, w, ev):
        self.desk.select(self)
        if ev.type == Gdk.EventType._2BUTTON_PRESS and ev.button == 1:
            self.app.launch()
        elif ev.button == 3:
            self.desk.shell.context_menu_for_app(self.app, ev.x_root, ev.y_root)
        return True


class Desktop(Gtk.Window):
    def __init__(self, shell):
        super().__init__(application=shell.app)
        self.shell = shell
        self.set_decorated(False)
        geo, mon = layer.monitor_geometry()
        layer.setup(self, "pionix-desktop", layer.L.BACKGROUND,
                    (layer.E.TOP, layer.E.BOTTOM, layer.E.LEFT, layer.E.RIGHT),
                    layer.K.NONE, exclusive=-1, monitor=mon)
        self.pixbuf = None
        self.wall_key = None
        self.area = Gtk.Overlay()
        # no cairo "draw" handlers: Buildroot's PyGObject has no pycairo
        # integration. The solid colour is CSS, the wallpaper a Gtk.Image.
        self.set_name("pionix-desktop")
        self.bg_css = Gtk.CssProvider()
        self.get_style_context().add_provider(self.bg_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)
        # Gtk.Layout has no minimum size, so a large wallpaper image never
        # stops the surface from shrinking when the resolution goes down.
        self.wall = Gtk.Layout()
        self.wall.set_name("pionix-desktop-bg")
        self.wall.get_style_context().add_provider(self.bg_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)
        self.draw = Gtk.Image()
        self.wall.put(self.draw, 0, 0)
        # the Layout has its own input window: clicks on the empty desktop land
        # here and do not reach the outer EventBox
        self.wall.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.wall.connect("button-press-event", lambda w, ev: self._press(w, ev))
        self.area.add(self.wall)
        self._apply_color()
        self.grid = Gtk.FlowBox()
        self.grid.set_orientation(Gtk.Orientation.VERTICAL)
        self.grid.set_selection_mode(Gtk.SelectionMode.NONE)
        self.grid.set_valign(Gtk.Align.START)
        self.grid.set_halign(Gtk.Align.START)
        self.grid.set_max_children_per_line(7)
        self.grid.set_row_spacing(6)
        self.grid.set_column_spacing(6)
        self.grid.set_margin_top(18)
        self.grid.set_margin_start(14)
        self.area.add_overlay(self.grid)
        self.area.set_overlay_pass_through(self.grid, False)
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.add(self.area)
        ev.connect("button-press-event", self._press)
        self.add(ev)
        self.selected = None
        self.connect("size-allocate", lambda *_: self.load_wallpaper())

    # -------------------------------------------------------------- wallpaper
    def _apply_color(self):
        r, g, b = (int(c * 255) for c in _hex_rgb(self.shell.settings.get("wallpaper_color", "#1F2933")))
        css = f"#pionix-desktop, #pionix-desktop-bg {{ background-color: rgb({r},{g},{b}); background-image: none; }}"
        self.bg_css.load_from_data(css.encode())

    def _show(self):
        if self.pixbuf is None or self.shell.settings.get("wallpaper") == "color":
            self.draw.clear()
        else:
            self.draw.set_from_pixbuf(self.pixbuf)

    def load_wallpaper(self, force=False):
        s = self.shell.settings
        self._apply_color()
        a = self.wall.get_allocation()
        # rendered at 1x: HiDPI would need a cairo surface (no pycairo here)
        sc = 1
        w, h = max(1, a.width * sc), max(1, a.height * sc)
        key = (s.get("wallpaper"), w, h)
        if key == self.wall_key and not force:
            return
        self.wall_key = key
        if s.get("wallpaper") == "color" or w < 16:
            self.pixbuf = None
            self._show()
            return
        path = config.wallpaper_path(s.get("wallpaper", "orbita"))
        if not os.path.exists(path):
            path = config.wallpaper_path("orbita")

        def work():
            pb = render_wallpaper(path, w, h)
            GLib.idle_add(self._set_pixbuf, key, pb)
        threading.Thread(target=work, daemon=True).start()

    def _set_pixbuf(self, key, pb):
        if key == self.wall_key:
            self.pixbuf = pb
            self._show()
        return False

    # -------------------------------------------------------------- icons
    def set_apps(self, apps):
        for child in self.grid.get_children():
            self.grid.remove(child)
        if not self.shell.settings.get("desktop_icons", True):
            return
        for app in [a for a in apps if a.desktop_icon]:
            self.grid.add(DesktopIcon(self, app))
        self.grid.show_all()

    def select(self, icon):
        if self.selected is not None:
            self.selected.get_style_context().remove_class("px-selected")
        self.selected = icon
        if icon is not None:
            icon.get_style_context().add_class("px-selected")

    def _press(self, w, ev):
        self.select(None)
        if ev.button == 3:
            self.shell.desktop_menu(ev.x_root, ev.y_root)
            return True
        return False
