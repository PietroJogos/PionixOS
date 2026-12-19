# SPDX-License-Identifier: MIT
"""Taskbar: start button, search, open windows, status tray, clock."""

import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from .. import apps as appmod, config, icons  # noqa: E402
from . import layer  # noqa: E402


class Panel(Gtk.Window):
    def __init__(self, shell):
        super().__init__(application=shell.app)
        self.shell = shell
        self.set_decorated(False)
        s = shell.settings
        self.height = config.PANEL_SIZES.get(s.get("panel_size"), 44)
        self.top = s.get("panel_position") == "top"
        _, mon = layer.monitor_geometry()
        edge = layer.E.TOP if self.top else layer.E.BOTTOM
        layer.setup(self, "pionix-panel", layer.L.TOP, (edge, layer.E.LEFT, layer.E.RIGHT),
                    layer.K.NONE, exclusive=self.height, monitor=mon)
        self.set_size_request(-1, self.height)
        ctx = self.get_style_context()
        ctx.add_class("px-panel")
        if self.top:
            ctx.add_class("top")
        self.fg = config.palette(s)["fg"]
        self.icon_px = 20 if self.height < 40 else (24 if self.height < 50 else 28)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        box.set_margin_start(6)
        box.set_margin_end(6)
        self.add(box)

        # start button (Pionix logo)
        self.start_btn = Gtk.Button()
        self.start_btn.get_style_context().add_class("px-start")
        self.start_btn.add(icons.app_image("pionix-about", self.icon_px + 4))
        self.start_btn.set_tooltip_text(shell._("Menu de aplicativos (Super)"))
        self.start_btn.connect("clicked", lambda *_: shell.toggle_menu())
        box.pack_start(self.start_btn, False, False, 0)

        # search "field" (opens the menu with the search box focused)
        self.search_btn = Gtk.Button()
        self.search_btn.get_style_context().add_class("px-search")
        sb = Gtk.Box(spacing=8)
        sb.pack_start(icons.ui_image("search", 16, config.palette(s)["fg_dim"]), False, False, 0)
        sb.pack_start(Gtk.Label(label=shell._("Pesquisar")), False, False, 0)
        self.search_btn.add(sb)
        self.search_btn.set_valign(Gtk.Align.CENTER)
        self.search_btn.connect("clicked", lambda *_: shell.toggle_menu(search=True))
        if self.height >= 40:
            box.pack_start(self.search_btn, False, False, 4)

        sep = Gtk.Box()
        sep.get_style_context().add_class("px-sep")
        box.pack_start(sep, False, False, 0)

        # open windows
        self.tasks_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
        scroller.add(self.tasks_box)
        box.pack_start(scroller, True, True, 0)

        # tray
        self.net_btn = self._tray_button("network-offline", shell._("Rede"), shell.open_network)
        self.vol_btn = self._tray_button("volume-high", shell._("Volume"), shell.open_volume)
        self.bell_btn = Gtk.Button()
        bell_overlay = Gtk.Overlay()
        self.bell_img = icons.ui_image("bell", self.icon_px - 4, self.fg)
        bell_overlay.add(self.bell_img)
        self.badge = Gtk.Label(label="")
        self.badge.get_style_context().add_class("px-badge")
        self.badge.set_halign(Gtk.Align.END)
        self.badge.set_valign(Gtk.Align.START)
        self.badge.set_no_show_all(True)
        bell_overlay.add_overlay(self.badge)
        self.bell_btn.add(bell_overlay)
        self.bell_btn.set_tooltip_text(shell._("Notificações"))
        self.bell_btn.connect("clicked", lambda b: shell.open_notifications(b))
        for b in (self.net_btn, self.vol_btn, self.bell_btn):
            box.pack_start(b, False, False, 0)

        # clock
        self.clock_btn = Gtk.Button()
        self.clock_btn.get_style_context().add_class("px-clock")
        cb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        cb.set_valign(Gtk.Align.CENTER)
        self.time_lbl = Gtk.Label(label="--:--")
        self.date_lbl = Gtk.Label(label="")
        self.date_lbl.get_style_context().add_class("px-date")
        cb.pack_start(self.time_lbl, False, False, 0)
        if s.get("clock_date", True) and self.height >= 40:
            cb.pack_start(self.date_lbl, False, False, 0)
        self.clock_btn.add(cb)
        self.clock_btn.connect("clicked", lambda b: shell.open_calendar(b))
        box.pack_start(self.clock_btn, False, False, 2)

        self.task_buttons = {}
        self._last_clock = None
        self.update_clock()

    def _tray_button(self, icon, tip, cb):
        btn = Gtk.Button()
        img = icons.ui_image(icon, self.icon_px - 4, self.fg)
        btn.add(img)
        btn.img = img
        btn.set_tooltip_text(tip)
        btn.connect("clicked", lambda b: cb(b))
        return btn

    # ------------------------------------------------------------ updates
    def set_tray_icon(self, btn, name, tip=None):
        icons.set_ui_image(btn.img, name, self.icon_px - 4, self.fg)
        if tip:
            btn.set_tooltip_text(tip)

    def set_unread(self, n):
        if n > 0:
            self.badge.set_text(str(n) if n < 100 else "99+")
            self.badge.show()
        else:
            self.badge.hide()
        icons.set_ui_image(self.bell_img, "bell-off" if self.shell.settings["notifications"].get("dnd")
                           else "bell", self.icon_px - 4, self.fg)

    def update_clock(self):
        s = self.shell.settings
        now = time.localtime()
        if s.get("clock_24h", True):
            fmt = "%H:%M:%S" if s.get("clock_seconds") else "%H:%M"
        else:
            fmt = "%I:%M:%S %p" if s.get("clock_seconds") else "%I:%M %p"
        text = time.strftime(fmt, now)
        if text != self._last_clock:
            self._last_clock = text
            self.time_lbl.set_text(text)
            self.date_lbl.set_text(self.shell.i18n.short_date(now))
            self.clock_btn.set_tooltip_text(self.shell.i18n.long_date(now))
        return True

    def update_tasks(self, windows, apps):
        alive = set()
        for w in windows:
            wid = w["id"]
            alive.add(wid)
            btn = self.task_buttons.get(wid)
            if btn is None:
                btn = self._task_button(wid)
                self.task_buttons[wid] = btn
                self.tasks_box.pack_start(btn, False, False, 0)
                btn.show_all()
            app = appmod.icon_for_app_id(apps, w["app_id"])
            icon = app.icon if app else ("pionix-terminal" if w["app_id"] == "foot" else "")
            if btn.icon_name != icon:
                btn.icon_name = icon
                btn.box.remove(btn.img)
                btn.img = icons.app_image(icon or "pionix-terminal", self.icon_px - 2)
                btn.box.pack_start(btn.img, False, False, 0)
                btn.box.reorder_child(btn.img, 0)
                btn.img.show()
            title = w["title"] or (app.name if app else w["app_id"]) or "?"
            btn.label.set_text(title)
            btn.set_tooltip_text(title)
            ctx = btn.get_style_context()
            for cls, on in (("px-active", w["activated"] and not w["minimized"]),
                            ("px-minimized", w["minimized"])):
                (ctx.add_class if on else ctx.remove_class)(cls)
        for wid in list(self.task_buttons):
            if wid not in alive:
                self.task_buttons.pop(wid).destroy()

    def _task_button(self, wid):
        btn = Gtk.Button()
        btn.get_style_context().add_class("px-task")
        btn.box = Gtk.Box(spacing=8)
        btn.icon_name = None
        btn.img = Gtk.Image()
        btn.box.pack_start(btn.img, False, False, 0)
        btn.label = Gtk.Label()
        btn.label.set_ellipsize(Pango.EllipsizeMode.END)
        btn.label.set_max_width_chars(18)
        btn.label.set_xalign(0)
        if self.shell.settings.get("panel_labels", True):
            btn.box.pack_start(btn.label, False, False, 0)
        btn.add(btn.box)
        btn.connect("clicked", lambda *_: self.shell.toplevels.toggle(wid))
        btn.connect("button-press-event", self._task_press, wid)
        return btn

    def _task_press(self, btn, ev, wid):
        if ev.button == 3:
            self.shell.task_menu(wid, btn)
            return True
        if ev.button == 2:
            self.shell.toplevels.command("close", wid)
            return True
        return False

    def anchor_y(self, card_h):
        geo, _ = layer.monitor_geometry()
        if self.top:
            return self.height + 6
        return geo.height - self.height - card_h - 6

    def widget_x(self, widget):
        x, _ = widget.translate_coordinates(self, 0, 0)
        return x
