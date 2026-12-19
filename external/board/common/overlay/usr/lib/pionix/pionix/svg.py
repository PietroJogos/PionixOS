# SPDX-License-Identifier: MIT
"""SVG -> GdkPixbuf without cairo bindings and without the gdk-pixbuf SVG loader.

Buildroot builds librsvg without its gdk-pixbuf loader and PyGObject without
pycairo integration, so SVG files are rendered with Rsvg.Handle.get_pixbuf()
after rewriting the root element's width/height to the wanted pixel size
(every Pionix SVG has a viewBox, so the drawing scales; preserveAspectRatio
keeps working, e.g. "slice" for wallpapers = cover + centre crop)."""

import re

import gi
gi.require_version("Rsvg", "2.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Rsvg  # noqa: E402

_ROOT = re.compile(rb"<svg\b[^>]*>", re.S)
_WH = re.compile(rb"""\s(width|height)\s*=\s*("[^"]*"|'[^']*')""")


def _resize(data, w, h):
    m = _ROOT.search(data)
    if not m:
        return data
    tag = _WH.sub(b"", m.group(0))
    tag = tag[:4] + f' width="{int(w)}" height="{int(h)}"'.encode() + tag[4:]
    return data[:m.start()] + tag + data[m.end():]


def render_data(data, w, h):
    """Render SVG bytes to a w x h pixbuf; None on failure."""
    try:
        handle = Rsvg.Handle.new_from_data(_resize(data, w, h))
        pb = handle.get_pixbuf()
    except (GLib.Error, TypeError, ValueError):
        return None
    if pb is not None and (pb.get_width() != w or pb.get_height() != h):
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    return pb


def render_file(path, w, h=None):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    return render_data(data, w, h if h is not None else w)


def load_any(path, w, h=None):
    """Any image file (SVG via librsvg, others via GdkPixbuf) at w x h."""
    h = h if h is not None else w
    if path.lower().endswith((".svg", ".svgz")):
        return render_file(path, w, h)
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, True)
    except GLib.Error:
        return None
