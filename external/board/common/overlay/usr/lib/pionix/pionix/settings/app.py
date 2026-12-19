# SPDX-License-Identifier: MIT
"""Pionix Settings (Configurações): window, sidebar with search, page stack."""

import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import config, icons, pages  # noqa: E402
from ..i18n import Translator  # noqa: E402
from . import widgets  # noqa: E402

APP_ID = "org.pionix.Settings"


class SettingsWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.s = config.load()
        self.i18n = Translator(self.s.get("language"))
        self._ = self.i18n.gettext
        self.set_title(self._("Configurações"))
        self.set_icon_name("pionix-settings")
        self.set_default_size(980, 660)
        gs = Gtk.Settings.get_default()
        gs.set_property("gtk-application-prefer-dark-theme", self.s.get("theme") == "dark")
        css = Gtk.CssProvider()
        css.load_from_data((widgets.CSS + f"\n@define-color accent_color {config.accent(self.s)};\n").encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(root)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        side.get_style_context().add_class("px-sidebar")
        side.set_size_request(250, -1)
        head = Gtk.Box(spacing=10)
        head.set_margin_top(16)
        head.set_margin_start(16)
        head.pack_start(icons.app_image("pionix-settings", 32), False, False, 0)
        hl = Gtk.Label(label=self._("Configurações"), xalign=0)
        hl.get_style_context().add_class("px-group-title")
        hl.set_margin_top(0)
        head.pack_start(hl, False, False, 0)
        side.pack_start(head, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(self._("Pesquisar configurações"))
        self.search.set_margin_start(12)
        self.search.set_margin_end(12)
        self.search.connect("search-changed", self._filter)
        side.pack_start(self.search, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.connect("row-selected", self._row_selected)
        fg = config.palette(self.s)["fg"]
        for pid, title, icon, _kw in pages.PAGES:
            row = Gtk.ListBoxRow()
            row.pid = pid
            b = Gtk.Box(spacing=12)
            b.pack_start(icons.ui_image(icon, 18, fg), False, False, 0)
            b.pack_start(Gtk.Label(label=self._(title), xalign=0), True, True, 0)
            row.add(b)
            self.list.add(row)
        self.list.set_filter_func(self._filter_func)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.list)
        side.pack_start(sc, True, True, 0)
        root.pack_start(side, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        root.pack_start(self.stack, True, True, 0)
        self.built = {}
        self.show_all()

    # ------------------------------------------------------------ pages
    def _build(self, pid):
        from . import p_devices, p_display, p_network, p_personal, p_region, p_system
        table = {
            "sistema": p_system.SystemPage, "sobre": p_system.AboutPage,
            "tela": p_display.DisplayPage, "personalizacao": p_personal.PersonalPage,
            "dispositivos": p_devices.DevicesPage, "audio": p_devices.AudioPage,
            "rede": p_network.NetworkPage, "idioma": p_region.RegionPage,
            "energia": p_region.PowerPage,
        }
        try:
            page = table[pid](self)
        except Exception as exc:  # noqa: BLE001 - show the error instead of crashing
            import traceback
            traceback.print_exc()
            page = widgets.Page(self._("Erro"), f"{pid}: {exc}")
        page.show_all()
        self.stack.add_named(page, pid)
        self.built[pid] = page
        return page

    def open_page(self, pid):
        for row in self.list.get_children():
            if row.pid == pid:
                self.list.select_row(row)
                return True
        return False

    def _row_selected(self, lb, row):
        if row is None:
            return
        page = self.built.get(row.pid) or self._build(row.pid)
        self.stack.set_visible_child(page)
        page.on_show()

    def _filter_func(self, row):
        q = self.search.get_text().strip()
        if not q:
            return True
        return any(pid == row.pid for pid, _t, _i in pages.match(q, self._))

    def _filter(self, *args):
        self.list.invalidate_filter()
        for row in self.list.get_children():
            if row.get_child_visible() and self._filter_func(row):
                self.list.select_row(row)
                break

    # ------------------------------------------------------------ saving
    def save(self, compositor=False, gtk=False):
        """Persist settings; regenerate derived files; notify the compositor."""
        config.save(self.s)
        try:
            config.write_all(self.s)
        except OSError as exc:
            print("pionix-settings: cannot write config:", exc, file=sys.stderr)
        if compositor:
            config.reconfigure_compositor()
        if gtk:
            Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme",
                                                    self.s.get("theme") == "dark")


class SettingsApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        page = "sistema"
        if "--page" in args:
            i = args.index("--page")
            if i + 1 < len(args):
                page = args[i + 1]
        if self.win is None:
            self.win = SettingsWindow(self)
        self.win.present()
        if not self.win.open_page(page):
            self.win.open_page("sistema")
        return 0


def main():
    # app_id on Wayland = prgname: match org.pionix.Settings.desktop
    GLib.set_prgname("org.pionix.Settings")
    return SettingsApp().run(sys.argv)
