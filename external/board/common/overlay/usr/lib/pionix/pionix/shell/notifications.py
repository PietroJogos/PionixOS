# SPDX-License-Identifier: MIT
"""Notification server (org.freedesktop.Notifications, spec 1.2 subset) with
on-screen toasts and a history for the notification centre."""

import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from .. import VERSION, icons  # noqa: E402
from . import layer  # noqa: E402

XML = """<node><interface name="org.freedesktop.Notifications">
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="Notify">
 <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
 <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
 <arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/>
</method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
<method name="GetServerInformation">
 <arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/>
</method>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
<signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
</interface></node>"""

PATH = "/org/freedesktop/Notifications"
IFACE = "org.freedesktop.Notifications"
MAX_TOASTS = 4
MAX_HISTORY = 50


class Notifications:
    def __init__(self, shell):
        self.shell = shell
        self.next_id = 1
        self.history = []      # newest last
        self.unread = 0
        self.toasts = {}       # id -> widget
        self.timers = {}
        self.conn = None
        self.window = None
        self._build_window()
        self.owner = Gio.bus_own_name(Gio.BusType.SESSION, IFACE,
                                      Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                                      self._bus_acquired, None, self._name_lost)

    # ------------------------------------------------------------ D-Bus
    def _bus_acquired(self, conn, name):
        self.conn = conn
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        conn.register_object(PATH, info, self._method, None, None)

    def _name_lost(self, conn, name):
        print("pionix-shell: another notification server owns", name)

    def _method(self, conn, sender, path, iface, method, params, inv):
        if method == "GetCapabilities":
            inv.return_value(GLib.Variant("(as)", (["body", "actions", "persistence"],)))
        elif method == "GetServerInformation":
            inv.return_value(GLib.Variant("(ssss)", ("Pionix", "Pionix OS", VERSION, "1.2")))
        elif method == "CloseNotification":
            nid = params.unpack()[0]
            self.close(nid, 3)
            inv.return_value(None)
        elif method == "Notify":
            app, replaces, icon, summary, body, actions, hints, timeout = params.unpack()
            urgency = hints.get("urgency", 1) if isinstance(hints, dict) else 1
            nid = self.notify(summary, body, icon or "", app_name=app, replaces=replaces,
                              actions=actions, timeout=timeout, urgency=urgency)
            inv.return_value(GLib.Variant("(u)", (nid,)))
        else:
            inv.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def _emit(self, signal, args):
        if self.conn:
            try:
                self.conn.emit_signal(None, PATH, IFACE, signal, args)
            except GLib.Error:
                pass

    # ------------------------------------------------------------ toasts
    def _build_window(self):
        w = Gtk.Window(application=self.shell.app)
        w.set_decorated(False)
        layer.make_transparent(w)
        _, mon = layer.monitor_geometry()
        layer.setup(w, "pionix-notifications", layer.L.OVERLAY, (layer.E.TOP, layer.E.RIGHT),
                    layer.K.NONE, monitor=mon)
        from gi.repository import GtkLayerShell
        GtkLayerShell.set_margin(w, layer.E.TOP, 10)
        GtkLayerShell.set_margin(w, layer.E.RIGHT, 10)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.box.set_size_request(360, -1)
        w.add(self.box)
        self.window = w

    def _icon_widget(self, icon, size=32):
        if icon and (icon.startswith("pionix-") or icon.startswith("/")):
            return icons.app_image(icon, size)
        if icon:
            img = icons.app_image(icon, size)
            if img.get_storage_type() != Gtk.ImageType.EMPTY:
                return img
        return icons.ui_image("bell", size - 8, self.shell.palette["accent"])

    def _toast(self, n):
        ev = Gtk.EventBox()
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.get_style_context().add_class("px-toast")
        if n["urgency"] == 2:
            card.get_style_context().add_class("px-critical")
        card.pack_start(self._icon_widget(n["icon"]), False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        s = Gtk.Label(label=n["summary"], xalign=0)
        s.get_style_context().add_class("px-summary")
        s.set_ellipsize(Pango.EllipsizeMode.END)
        text.pack_start(s, False, False, 0)
        if n["body"]:
            b = Gtk.Label(xalign=0)
            b.set_markup(_safe_markup(n["body"]))
            b.get_style_context().add_class("px-body")
            b.set_line_wrap(True)
            b.set_max_width_chars(38)
            b.set_lines(3)
            b.set_ellipsize(Pango.EllipsizeMode.END)
            text.pack_start(b, False, False, 0)
        card.pack_start(text, True, True, 0)
        close = Gtk.Button()
        close.add(icons.ui_image("close", 14, self.shell.palette["fg_dim"]))
        close.set_valign(Gtk.Align.START)
        close.connect("clicked", lambda *_: self.close(n["id"], 2))
        card.pack_start(close, False, False, 0)
        ev.add(card)
        ev.connect("button-press-event", lambda *_: self._clicked(n))
        return ev

    def _clicked(self, n):
        if "default" in n["actions"]:
            self._emit("ActionInvoked", GLib.Variant("(us)", (n["id"], "default")))
        self.close(n["id"], 2)
        return True

    def notify(self, summary, body="", icon="", app_name="Pionix", replaces=0, actions=(),
               timeout=-1, urgency=1):
        nid = replaces if replaces else self.next_id
        if not replaces:
            self.next_id += 1
        acts = list(actions or [])
        n = {"id": nid, "summary": summary or app_name, "body": body or "", "icon": icon,
             "app": app_name, "time": time.time(),
             "actions": dict(zip(acts[0::2], acts[1::2])), "urgency": urgency}
        self.history = [h for h in self.history if h["id"] != nid] + [n]
        self.history = self.history[-MAX_HISTORY:]
        self.unread += 0 if replaces else 1
        self.shell.on_notifications_changed()
        dnd = self.shell.settings["notifications"].get("dnd")
        if dnd and urgency < 2:
            return nid
        if nid in self.toasts:
            self.toasts.pop(nid).destroy()
        while len(self.toasts) >= MAX_TOASTS:
            oldest = next(iter(self.toasts))
            self._remove_toast(oldest)
        t = self._toast(n)
        self.toasts[nid] = t
        self.box.pack_start(t, False, False, 0)
        t.show_all()
        self.window.show_all()
        if timeout != 0 and urgency < 2:
            ms = 5000 if timeout < 0 else max(1500, min(timeout, 30000))
            old = self.timers.pop(nid, None)
            if old:
                GLib.source_remove(old)
            self.timers[nid] = GLib.timeout_add(ms, self._expire, nid)
        return nid

    def _expire(self, nid):
        self.timers.pop(nid, None)
        self.close(nid, 1)
        return False

    def _remove_toast(self, nid):
        t = self.toasts.pop(nid, None)
        if t:
            t.destroy()
        timer = self.timers.pop(nid, None)
        if timer:
            GLib.source_remove(timer)
        if not self.toasts:
            self.window.hide()

    def close(self, nid, reason):
        self._remove_toast(nid)
        self._emit("NotificationClosed", GLib.Variant("(uu)", (nid, reason)))

    def clear_history(self):
        self.history = []
        self.unread = 0
        self.shell.on_notifications_changed()

    def mark_read(self):
        self.unread = 0
        self.shell.on_notifications_changed()

    def restyle(self):
        for nid in list(self.toasts):
            self._remove_toast(nid)


def _safe_markup(text):
    """Body may contain the spec's basic markup; fall back to escaped text."""
    try:
        from gi.repository import Pango as P
        P.parse_markup(text, -1, "_")
        return text
    except Exception:  # noqa: BLE001
        return GLib.markup_escape_text(text)
