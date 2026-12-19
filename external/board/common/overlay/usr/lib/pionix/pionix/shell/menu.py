# SPDX-License-Identifier: MIT
"""Application menu with search (apps + Settings pages)."""

import os
import pwd

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from .. import icons, pages, util  # noqa: E402
from . import layer  # noqa: E402


class AppMenu:
    WIDTH = 560
    HEIGHT = 540

    def __init__(self, shell):
        self.shell = shell
        _ = shell._
        self.fly = layer.Flyout(shell.app, "pionix-menu")
        self.fly.on_close = self._closed
        pal = shell.palette

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.set_size_request(self.WIDTH, self.HEIGHT)

        self.entry = Gtk.SearchEntry()
        self.entry.set_placeholder_text(_("Pesquisar aplicativos e configurações"))
        self.entry.get_style_context().add_class("px-menu-search")
        self.entry.connect("search-changed", lambda *_: self.refresh())
        self.entry.connect("activate", lambda *_: self.activate_first())
        self.entry.connect("key-press-event", self._entry_key)
        card.pack_start(self.entry, False, False, 0)

        self.section = Gtk.Label(label=_("Aplicativos"), xalign=0)
        self.section.get_style_context().add_class("px-section")
        card.pack_start(self.section, False, False, 0)

        self.stack = Gtk.Stack()
        self.grid = Gtk.FlowBox()
        self.grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.grid.set_activate_on_single_click(True)
        self.grid.set_max_children_per_line(5)
        self.grid.set_min_children_per_line(5)
        self.grid.set_homogeneous(True)
        self.grid.set_valign(Gtk.Align.START)
        self.grid.connect("child-activated", lambda fb, ch: self._launch(ch.item))
        gs = Gtk.ScrolledWindow()
        gs.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        gs.add(self.grid)
        self.stack.add_named(gs, "grid")

        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.results.set_activate_on_single_click(True)
        self.results.connect("row-activated", lambda lb, row: self._launch(row.item))
        rs = Gtk.ScrolledWindow()
        rs.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rs.add(self.results)
        self.stack.add_named(rs, "results")
        self.empty = Gtk.Label(label=_("Nenhum resultado"))
        self.empty.get_style_context().add_class("px-dim")
        self.stack.add_named(self.empty, "empty")
        card.pack_start(self.stack, True, True, 0)

        footer = Gtk.Box(spacing=8)
        footer.get_style_context().add_class("px-menu-footer")
        user = Gtk.Box(spacing=8)
        user.pack_start(icons.app_image("pionix-about", 28), False, False, 0)
        try:
            uname = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0] or pwd.getpwuid(os.getuid()).pw_name
        except KeyError:
            uname = "Pionix"
        ul = Gtk.Label(label=uname)
        user.pack_start(ul, False, False, 0)
        footer.pack_start(user, False, False, 4)
        for icon, tip, cb in (
                ("power", _("Desligar ou reiniciar"), self.shell.open_power),
                ("system", _("Configurações"), lambda: self._run(["pionix-settings"])),
                ("folder", _("Arquivos"), lambda: self._run(["pionix-files"]))):
            b = Gtk.Button()
            b.get_style_context().add_class("px-flat")
            b.add(icons.ui_image(icon, 18, pal["fg"]))
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, c=cb: (self.fly.dismiss(), c()))
            footer.pack_end(b, False, False, 0)
        card.pack_start(footer, False, False, 0)
        self.fly.set_card(card)
        self.apps = []

    def set_apps(self, apps):
        self.apps = apps
        for c in self.grid.get_children():
            self.grid.remove(c)
        for a in apps:
            child = Gtk.FlowBoxChild()
            child.item = ("app", a)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.pack_start(icons.app_image(a.icon, 40), False, False, 0)
            lbl = Gtk.Label(label=a.name, justify=Gtk.Justification.CENTER)
            lbl.set_line_wrap(True)
            lbl.set_max_width_chars(11)
            lbl.set_lines(2)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(lbl, False, False, 0)
            child.add(box)
            child.set_tooltip_text(a.comment or a.name)
            self.grid.add(child)
        self.grid.show_all()

    def _row(self, item, icon_widget, title, subtitle):
        row = Gtk.ListBoxRow()
        row.item = item
        box = Gtk.Box(spacing=12)
        box.pack_start(icon_widget, False, False, 0)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
        if subtitle:
            sl = Gtk.Label(label=subtitle, xalign=0)
            sl.get_style_context().add_class("px-dim")
            sl.set_ellipsize(Pango.EllipsizeMode.END)
            t.pack_start(sl, False, False, 0)
        box.pack_start(t, True, True, 0)
        row.add(box)
        return row

    def refresh(self):
        _ = self.shell._
        q = self.entry.get_text().strip()
        if not q:
            self.section.set_text(_("Aplicativos"))
            self.stack.set_visible_child_name("grid")
            return
        for r in self.results.get_children():
            self.results.remove(r)
        found = [a for a in self.apps if a.matches(q)]
        for a in found:
            self.results.add(self._row(("app", a), icons.app_image(a.icon, 32), a.name,
                                       a.comment or a.generic))
        for pid, title, icon in pages.match(q, _):
            self.results.add(self._row(("page", pid), icons.ui_image(icon, 24, self.shell.palette["accent"]),
                                       title, _("Configurações")))
        n = len(self.results.get_children())
        self.section.set_text(_("Resultados da pesquisa") if n else "")
        if n:
            self.results.show_all()
            self.results.select_row(self.results.get_row_at_index(0))
            self.stack.set_visible_child_name("results")
        else:
            self.stack.set_visible_child_name("empty")

    def activate_first(self):
        if self.entry.get_text().strip():
            row = self.results.get_selected_row() or self.results.get_row_at_index(0)
            if row:
                self._launch(row.item)
        else:
            sel = self.grid.get_selected_children()
            if sel:
                self._launch(sel[0].item)

    def _entry_key(self, w, ev):
        if ev.keyval in (Gdk.KEY_Down, Gdk.KEY_Up) and self.entry.get_text().strip():
            rows = self.results.get_children()
            if not rows:
                return True
            cur = self.results.get_selected_row()
            i = cur.get_index() if cur else -1
            i = max(0, min(len(rows) - 1, i + (1 if ev.keyval == Gdk.KEY_Down else -1)))
            self.results.select_row(rows[i])
            return True
        if ev.keyval == Gdk.KEY_Down:
            first = self.grid.get_child_at_index(0)
            if first:
                self.grid.select_child(first)
                first.grab_focus()
            return True
        return False

    def _launch(self, item):
        kind, val = item
        self.fly.dismiss()
        if kind == "app":
            val.launch()
        else:
            self._run(["pionix-settings", "--page", val])

    def _run(self, cmd):
        util.spawn(cmd)

    def _closed(self):
        self.shell.panel_mark_open(self.shell.panel.start_btn, False)
        return False

    def visible(self):
        return self.fly.get_visible()

    def show(self, search=False):
        self.entry.set_text("")
        self.refresh()
        _w, h = self.fly.card_size()
        self.fly.popup_at(8, self.shell.panel.anchor_y(h))
        self.entry.grab_focus()
        self.shell.panel_mark_open(self.shell.panel.start_btn, True)

    def hide(self):
        self.fly.dismiss()
