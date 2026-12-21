# SPDX-License-Identifier: MIT
"""Layer-shell helpers and the Flyout: a transparent full-screen overlay
surface that hosts a popup card (menus, calendar, power dialog...). A click
outside the card or Esc closes it. This works the same on every compositor
that implements wlr-layer-shell, without relying on xdg-popup grabs."""

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

# Flyout animation: "full" (fade + rise), "lite" (short fade) or "off";
# set by the shell from the effects profile (perf.effects)
ANIMATION = {"mode": "full"}

L = GtkLayerShell.Layer
E = GtkLayerShell.Edge
K = GtkLayerShell.KeyboardMode


def monitor_geometry():
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    if mon is None:
        r = Gdk.Rectangle()
        r.x, r.y, r.width, r.height = 0, 0, 1280, 720
        return r, None
    return mon.get_geometry(), mon


def setup(win, namespace, layer, anchors=(), keyboard=K.NONE, exclusive=None, monitor=None):
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_namespace(win, namespace)
    GtkLayerShell.set_layer(win, layer)
    for e in (E.TOP, E.BOTTOM, E.LEFT, E.RIGHT):
        GtkLayerShell.set_anchor(win, e, e in anchors)
    GtkLayerShell.set_keyboard_mode(win, keyboard)
    if exclusive is not None:
        GtkLayerShell.set_exclusive_zone(win, exclusive)
    if monitor is not None:
        GtkLayerShell.set_monitor(win, monitor)


def make_transparent(win):
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    # transparency comes from CSS on an RGBA visual (no cairo draw handler:
    # Buildroot's PyGObject is built without pycairo integration)
    win.get_style_context().add_class("px-transparent")


class Flyout(Gtk.Window):
    def __init__(self, app, namespace, dim=0.0, keyboard=True):
        super().__init__(application=app)
        self.set_decorated(False)
        make_transparent(self)
        _, mon = monitor_geometry()
        setup(self, namespace, L.OVERLAY, (E.TOP, E.BOTTOM, E.LEFT, E.RIGHT),
              K.EXCLUSIVE if keyboard else K.NONE, exclusive=-1, monitor=mon)
        self.dim = dim
        if dim > 0:
            dim_css = Gtk.CssProvider()
            dim_css.load_from_data(
                f"window.px-transparent {{ background-color: rgba(0,0,0,{dim:.2f}); }}".encode())
            self.get_style_context().add_provider(dim_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)
        self.fixed = Gtk.Fixed()
        self.add(self.fixed)
        self.card = None
        self.on_close = None
        self._tick = None
        self._closing = False
        self._pos = (0, 0)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("button-press-event", self._press)
        self.connect("key-press-event", self._key)
        self.connect("delete-event", lambda *_: self.dismiss() or True)

    def set_card(self, widget):
        if self.card is not None:
            self.fixed.remove(self.card)
        self.card = widget
        widget.get_style_context().add_class("px-flyout")
        self.fixed.put(widget, 0, 0)

    def card_size(self):
        self.card.show_all()
        _, nat = self.card.get_preferred_size()
        return nat.width, nat.height

    def popup_at(self, x, y):
        geo, _ = monitor_geometry()
        w, h = self.card_size()
        x = max(8, min(int(x), geo.width - w - 8))
        y = max(8, min(int(y), geo.height - h - 8))
        self._stop_anim()
        self._pos = (x, y)
        self.fixed.move(self.card, x, y)
        if ANIMATION["mode"] != "off":
            self.card.set_opacity(0.0)
        self.show_all()
        self.present()
        self._animate(True)

    def popup_centered(self):
        geo, _ = monitor_geometry()
        w, h = self.card_size()
        self.popup_at((geo.width - w) // 2, (geo.height - h) // 2)

    def _press(self, widget, ev):
        if self.card is None:
            self.dismiss()
            return True
        a = self.card.get_allocation()
        if not (a.x <= ev.x <= a.x + a.width and a.y <= ev.y <= a.y + a.height):
            self.dismiss()
            return True
        return False

    def _key(self, widget, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.dismiss()
            return True
        return False

    def _stop_anim(self):
        self._closing = False
        if self._tick is not None:
            self.remove_tick_callback(self._tick)
            self._tick = None
        if self.card is not None:
            self.card.set_opacity(1.0)
            self.fixed.move(self.card, *self._pos)

    def _animate(self, appear, done=None):
        """Card fades in rising a few pixels (appear) or fades out (dismiss),
        driven by the window's frame clock: one GTK repaint per frame."""
        mode = ANIMATION["mode"]
        if mode == "off" or self.card is None:
            if self.card is not None:
                self.card.set_opacity(1.0)
            if done:
                done()
            return
        dur = (0.17 if appear else 0.12) if mode == "full" else 0.10
        rise = 12 if (mode == "full" and appear) else 0
        x0, y0 = self._pos
        start = {"t": None}

        def tick(_w, clock):
            now = clock.get_frame_time() / 1e6
            if start["t"] is None:
                start["t"] = now
            p = min(1.0, (now - start["t"]) / dur)
            e = 1 - (1 - p) ** 3 if appear else p * p
            self.card.set_opacity(e if appear else 1.0 - e)
            if rise:
                self.fixed.move(self.card, x0, int(y0 + (1 - e) * rise))
            if p >= 1.0:
                self._tick = None
                if done:
                    done()
                return False
            return True
        self._tick = self.add_tick_callback(tick)

    def dismiss(self):
        if not self.get_visible() or self._closing:
            return
        self._stop_anim()
        self._closing = True

        def hidden():
            self._closing = False
            self.hide()
            if self.card is not None:
                self.card.set_opacity(1.0)
            if self.on_close:
                GLib.idle_add(self.on_close)
        self._animate(False, hidden)


def item_button(label, icon_widget=None, callback=None, css="px-item"):
    """Flat menu item: optional icon + label."""
    btn = Gtk.Button()
    btn.get_style_context().add_class(css)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    if icon_widget is not None:
        box.pack_start(icon_widget, False, False, 0)
    lbl = Gtk.Label(label=label, xalign=0)
    box.pack_start(lbl, True, True, 0)
    btn.add(box)
    if callback:
        btn.connect("clicked", lambda *_: callback())
    return btn
