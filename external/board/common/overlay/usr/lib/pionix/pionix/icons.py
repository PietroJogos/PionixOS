# SPDX-License-Identifier: MIT
"""Pionix icons: original SVG files rendered with librsvg (see svg.py).
UI icons use 'currentColor' and are recoloured at load time."""

import os

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from . import DATA_DIR, svg  # noqa: E402

ICON_DIR = os.path.join(DATA_DIR, "icons")
_cache = {}


def _svg_pixbuf(path, size, color=None):
    key = (path, size, color)
    if key in _cache:
        return _cache[key]
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        data = None
    pb = None
    if data is not None:
        if color:
            data = data.replace(b"currentColor", color.encode())
        pb = svg.render_data(data, size, size)
    _cache[key] = pb
    return pb


def ui_pixbuf(name, size, color, scale=1):
    return _svg_pixbuf(os.path.join(ICON_DIR, "ui", f"{name}.svg"), size * scale, color)


def app_pixbuf(icon, size, scale=1):
    """Icon= value of a .desktop file: Pionix icon, absolute path or theme name."""
    px = size * scale
    if not icon:
        icon = "pionix-terminal"
    if os.path.isabs(icon) and os.path.exists(icon):
        return svg.load_any(icon, px)
    own = os.path.join(ICON_DIR, "apps", f"{icon}.svg")
    if os.path.exists(own):
        return _svg_pixbuf(own, px)
    theme = Gtk.IconTheme.get_default()
    try:
        info = theme.lookup_icon(icon, px, Gtk.IconLookupFlags.FORCE_SIZE)
        if info:
            return info.load_icon()
    except Exception:  # noqa: BLE001
        pass
    return _svg_pixbuf(os.path.join(ICON_DIR, "apps", "pionix-terminal.svg"), px)


def _set(img, pb, widget_scale, lowres):
    """HiDPI needs a cairo surface; without pycairo integration (Buildroot's
    PyGObject) fall back to the 1x pixbuf."""
    if pb is None:
        return
    if widget_scale > 1:
        try:
            img.set_from_surface(Gdk.cairo_surface_create_from_pixbuf(pb, widget_scale, None))
            return
        except (TypeError, RuntimeError):
            pb = lowres() or pb
    img.set_from_pixbuf(pb)


def _image(pb, widget_scale, lowres=lambda: None):
    img = Gtk.Image()
    _set(img, pb, widget_scale, lowres)
    return img


def scale_factor():
    disp = Gdk.Display.get_default()
    if disp is None:
        return 1
    mon = disp.get_monitor(0)
    return max(1, mon.get_scale_factor()) if mon else 1


def ui_image(name, size, color):
    sc = scale_factor()
    return _image(ui_pixbuf(name, size, color, sc), sc, lambda: ui_pixbuf(name, size, color))


def app_image(icon, size):
    sc = scale_factor()
    return _image(app_pixbuf(icon, size, sc), sc, lambda: app_pixbuf(icon, size))


def set_ui_image(img, name, size, color):
    sc = scale_factor()
    _set(img, ui_pixbuf(name, size, color, sc), sc, lambda: ui_pixbuf(name, size, color))
