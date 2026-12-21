# SPDX-License-Identifier: MIT
"""pionix-shell: the Pionix Desktop shell process.

One GtkApplication (single instance, org.pionix.Shell) that owns:
desktop (wallpaper + icons + context menu), taskbar, application menu with
search, calendar, volume/network/notification flyouts, power dialog and the
notification server. Run again with --menu/--search/--power/--notifications/
--restart/--quit to control the running instance."""

import os
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell  # noqa: E402

from .. import VERSION, STAGE, apps as appmod, audio, config, icons, net, perf, sysinfo, util  # noqa: E402
from ..i18n import Translator  # noqa: E402
from . import layer, style  # noqa: E402
from .desktop import Desktop  # noqa: E402
from .menu import AppMenu  # noqa: E402
from .notifications import Notifications  # noqa: E402
from .panel import Panel  # noqa: E402
from .tasks import Toplevels  # noqa: E402

APP_ID = "org.pionix.Shell"


class Shell:
    def __init__(self, app):
        self.app = app
        self.settings = config.load()
        self.i18n = Translator(self.settings.get("language"))
        self._ = self.i18n.gettext
        self.palette = config.palette(self.settings)
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)
        self._apply_theme()
        self.apps = appmod.load_apps(self.settings.get("language", "pt_BR"))

        self.desktop = Desktop(self)
        self.desktop.set_apps(self.apps)
        self.desktop.show_all()
        self.panel = Panel(self)
        self.panel.show_all()
        self.menu = AppMenu(self)
        self.menu.set_apps(self.apps)
        self.notes = Notifications(self)
        self.toplevels = Toplevels(self._tasks_changed)
        self.flyouts = {}

        self._net_state = None
        self._usb = None
        self._temp_warned = 0
        self._uv_warned = False
        self._monitor = Gio.File.new_for_path(config.SETTINGS_FILE).monitor_file(
            Gio.FileMonitorFlags.NONE, None)
        self._monitor.connect("changed", self._settings_file_changed)
        self._reload_timer = None

        GLib.timeout_add_seconds(1, self.panel.update_clock)
        GLib.timeout_add_seconds(3, self._poll_status)
        GLib.timeout_add_seconds(1, self._first_status)
        self._audio_sinks = None
        self._audio_timer = None
        GLib.timeout_add_seconds(2, self._watch_audio)
        if not self.settings.get("first_run_done"):
            GLib.timeout_add_seconds(3, self._welcome)
        print(f"pionix-shell {VERSION}: ready", flush=True)

    # ------------------------------------------------------------ theming / reload
    def _apply_theme(self):
        gs = Gtk.Settings.get_default()
        gs.set_property("gtk-application-prefer-dark-theme", self.settings.get("theme") == "dark")
        fx = perf.effects(self.settings)
        layer.ANIMATION["mode"] = fx["animations"]
        gs.set_property("gtk-enable-animations", fx["animations"] != "off")
        self.css.load_from_data(style.css(self.settings).encode())

    def _settings_file_changed(self, *args):
        if self._reload_timer:
            GLib.source_remove(self._reload_timer)
        self._reload_timer = GLib.timeout_add(350, self.reload)

    def reload(self):
        self._reload_timer = None
        old = self.settings
        self.settings = config.load()
        self.i18n = Translator(self.settings.get("language"))
        self._ = self.i18n.gettext
        self.palette = config.palette(self.settings)
        self._apply_theme()
        keys = ("theme", "accent", "panel_size", "panel_position", "panel_labels", "language",
                "clock_date", "desktop_icons", "effects")
        if any(old.get(k) != self.settings.get(k) for k in keys):
            self.rebuild()
        else:
            self.panel.update_clock()
        if old.get("wallpaper") != self.settings.get("wallpaper") or \
                old.get("wallpaper_color") != self.settings.get("wallpaper_color"):
            self.desktop.load_wallpaper(force=True)
        self.panel.set_unread(self.notes.unread)
        return False

    def rebuild(self):
        """Recreate panel/menu/flyouts (theme, size, language changes)."""
        self.apps = appmod.load_apps(self.settings.get("language", "pt_BR"))
        for f in self.flyouts.values():
            f.destroy()
        self.flyouts = {}
        self.menu.fly.destroy()
        self.panel.destroy()
        self.panel = Panel(self)
        self.panel.show_all()
        self.menu = AppMenu(self)
        self.menu.set_apps(self.apps)
        self.desktop.set_apps(self.apps)
        self.notes.restyle()
        self._tasks_changed()
        self._net_state = None
        self._first_status()

    # ------------------------------------------------------------ tasks
    def _tasks_changed(self):
        self.panel.update_tasks(self.toplevels.list(), self.apps)

    def task_menu(self, wid, btn):
        w = self.toplevels.windows.get(wid)
        if not w:
            return
        _ = self._
        items = [
            (_("Restaurar") if w["minimized"] else _("Minimizar"), "go-up" if w["minimized"] else "go-back",
             lambda: self.toplevels.command("unminimize" if w["minimized"] else "minimize", wid)),
            (_("Restaurar tamanho") if w["maximized"] else _("Maximizar"), "display",
             lambda: self.toplevels.command("unmaximize" if w["maximized"] else "maximize", wid)),
            None,
            (_("Fechar janela"), "close", lambda: self.toplevels.command("close", wid)),
        ]
        self._menu_flyout("task", items, self.panel.widget_x(btn), None)

    # ------------------------------------------------------------ flyout helpers
    def panel_mark_open(self, btn, on):
        ctx = btn.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("px-open")

    def _flyout(self, name, build, btn=None, centered=False, dim=0.0):
        f = self.flyouts.get(name)
        if f is not None and f.get_visible():
            f.dismiss()
            return None
        if f is not None:
            f.destroy()
        f = layer.Flyout(self.app, f"pionix-{name}", dim=dim)
        f.set_card(build(f))
        self.flyouts[name] = f
        if btn is not None:
            self.panel_mark_open(btn, True)
            f.on_close = lambda: self.panel_mark_open(btn, False)
        if centered:
            f.popup_centered()
        else:
            w, h = f.card_size()
            x = self.panel.widget_x(btn) + btn.get_allocated_width() - w if btn else 8
            f.popup_at(x, self.panel.anchor_y(h))
        return f

    def _menu_flyout(self, name, items, x, y):
        """Context menu card at (x, y); y None = above/below the panel."""
        def build(f):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            box.set_size_request(230, -1)
            for it in items:
                if it is None:
                    box.pack_start(Gtk.Separator(), False, False, 0)
                    continue
                label, icon, cb = it
                box.pack_start(layer.item_button(
                    label, icons.ui_image(icon, 16, self.palette["fg"]),
                    lambda c=cb, fl=f: (fl.dismiss(), c())), False, False, 0)
            return box
        old = self.flyouts.pop(name, None)
        if old:
            old.destroy()
        f = layer.Flyout(self.app, f"pionix-{name}")
        card = build(f)
        card.get_style_context().add_class("px-context")
        f.set_card(card)
        self.flyouts[name] = f
        w, h = f.card_size()
        f.popup_at(x, self.panel.anchor_y(h) if y is None else y)

    # ------------------------------------------------------------ menu / power
    def toggle_menu(self, search=False):
        for f in self.flyouts.values():
            f.dismiss()
        if self.menu.visible():
            self.menu.hide()
        else:
            self.menu.show(search)

    def open_power(self):
        _ = self._

        def build(f):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            card.set_size_request(520, -1)
            head = Gtk.Box(spacing=14)
            head.pack_start(icons.app_image("pionix-about", 48), False, False, 0)
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t = Gtk.Label(label=_("Desligar o Pionix OS"), xalign=0)
            t.get_style_context().add_class("px-title")
            st = Gtk.Label(label=_("Salve seu trabalho antes de continuar."), xalign=0)
            st.get_style_context().add_class("px-subtitle")
            tb.pack_start(t, False, False, 0)
            tb.pack_start(st, False, False, 0)
            head.pack_start(tb, True, True, 0)
            card.pack_start(head, False, False, 0)
            row = Gtk.Box(spacing=10, homogeneous=True)
            status = Gtk.Label(label="")
            status.get_style_context().add_class("px-dim")

            def act(kind):
                if kind == "logout":
                    f.dismiss()
                    util.spawn(["labwc", "--exit"])
                    return
                status.set_text(_("Desligando…") if kind == "poweroff" else _("Reiniciando…"))
                for b in row.get_children():
                    b.set_sensitive(False)
                GLib.timeout_add(300, lambda: self._power(kind, status, row))
            for kind, icon, label, danger in (
                    ("poweroff", "power", _("Desligar"), True),
                    ("reboot", "restart", _("Reiniciar"), False),
                    ("logout", "logout", _("Sair da sessão"), False)):
                b = Gtk.Button()
                b.get_style_context().add_class("px-power-btn")
                if danger:
                    b.get_style_context().add_class("px-danger")
                bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
                bx.pack_start(icons.ui_image(icon, 28, self.palette["danger"] if danger else self.palette["fg"]),
                              False, False, 0)
                bx.pack_start(Gtk.Label(label=label), False, False, 0)
                b.add(bx)
                b.connect("clicked", lambda _b, k=kind: act(k))
                row.pack_start(b, True, True, 0)
            card.pack_start(row, False, False, 0)
            card.pack_start(status, False, False, 0)
            cancel = Gtk.Button(label=_("Cancelar"))
            cancel.set_halign(Gtk.Align.END)
            cancel.connect("clicked", lambda *_: f.dismiss())
            card.pack_start(cancel, False, False, 0)
            return card
        self.menu.hide()
        self._flyout("power", build, centered=True, dim=0.55)

    def _power(self, kind, status, row):
        rc, out, err = util.admin(kind, timeout=20)
        if rc != 0:
            status.set_text(self._("Falha: {msg}").format(msg=(err or out).strip()[:120]))
            for b in row.get_children():
                b.set_sensitive(True)
        return False

    # ------------------------------------------------------------ calendar
    def open_calendar(self, btn):
        _ = self._

        def build(f):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            now = time.localtime()
            big = Gtk.Label(label=time.strftime("%H:%M" if self.settings.get("clock_24h", True)
                                                else "%I:%M %p", now), xalign=0)
            big.get_style_context().add_class("px-big")
            card.pack_start(big, False, False, 0)
            d = Gtk.Label(label=self.i18n.long_date(now), xalign=0)
            d.get_style_context().add_class("px-subtitle")
            card.pack_start(d, False, False, 0)
            card.pack_start(Gtk.Separator(), False, False, 0)
            cal = Gtk.Calendar()
            cal.set_display_options(Gtk.CalendarDisplayOptions.SHOW_HEADING |
                                    Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES)
            card.pack_start(cal, False, False, 0)
            link = layer.item_button(_("Ajustar data e hora…"),
                                     icons.ui_image("clock", 16, self.palette["fg"]),
                                     lambda: (f.dismiss(), util.spawn(["pionix-settings", "--page", "idioma"])),
                                     css="px-flat")
            card.pack_start(link, False, False, 0)
            card.set_size_request(320, -1)
            return card
        self._flyout("calendar", build, btn)

    # ------------------------------------------------------------ volume
    def open_volume(self, btn):
        _ = self._

        def build(f):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_size_request(340, -1)
            t = Gtk.Label(label=_("Volume"), xalign=0)
            t.get_style_context().add_class("px-title")
            card.pack_start(t, False, False, 0)
            outs = audio.outputs()
            cur = audio.default_output(outs)
            vol, muted = (cur.volume, cur.muted) if cur else (None, None)
            row = Gtk.Box(spacing=8)
            mute_btn = Gtk.Button()
            mute_btn.get_style_context().add_class("px-flat")
            mute_img = icons.ui_image("volume-muted" if muted else "volume-high", 20, self.palette["fg"])
            mute_btn.add(mute_img)
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            scale.set_draw_value(True)
            scale.set_value_pos(Gtk.PositionType.RIGHT)
            scale.set_hexpand(True)
            row.pack_start(mute_btn, False, False, 0)
            row.pack_start(scale, True, True, 0)
            card.pack_start(row, False, False, 0)
            info = Gtk.Label(xalign=0)
            info.get_style_context().add_class("px-dim")
            info.set_line_wrap(True)
            card.pack_start(info, False, False, 0)
            if cur is None:
                info.set_text(_("Nenhum dispositivo de áudio encontrado."))
                scale.set_sensitive(False)
                mute_btn.set_sensitive(False)
            elif vol is None:
                info.set_text(_("Este dispositivo não tem controle de volume."))
                scale.set_sensitive(False)
            else:
                scale.set_value(min(vol, 100))
                info.set_text(_("Saída: {dev}").format(dev=_(cur.label)))
            # output choice right in the flyout (P2 jack, HDMI 1/2, USB)
            if len(outs) > 1:
                card.pack_start(Gtk.Separator(), False, False, 0)
                for o in outs:
                    mark = icons.ui_image("check" if o is cur else "audio", 16,
                                          self.palette["accent"] if o is cur else self.palette["fg"])
                    label = _(o.label) + ("" if o.available else " — " + _("nada conectado"))
                    item = layer.item_button(label, mark, lambda n=o.name: (audio.set_default(n), f.dismiss(),
                                                                            self._update_volume_icon()),
                                             css="px-flat")
                    if o is cur:
                        item.get_style_context().add_class("px-current")
                    card.pack_start(item, False, False, 0)
            pending = {"t": None}

            def changed(sc):
                if pending["t"]:
                    GLib.source_remove(pending["t"])

                def apply():
                    pending["t"] = None
                    audio.set_volume(sc.get_value())
                    self._update_volume_icon()
                    return False
                pending["t"] = GLib.timeout_add(120, apply)
            scale.connect("value-changed", changed)

            def toggle(_b):
                m = audio.toggle_mute()
                icons.set_ui_image(mute_img, "volume-muted" if m else "volume-high", 20, self.palette["fg"])
                self._update_volume_icon()
            mute_btn.connect("clicked", toggle)
            card.pack_start(Gtk.Separator(), False, False, 0)
            card.pack_start(layer.item_button(_("Configurações de som…"),
                                              icons.ui_image("audio", 16, self.palette["fg"]),
                                              lambda: (f.dismiss(), util.spawn(["pionix-settings", "--page", "audio"])),
                                              css="px-flat"), False, False, 0)
            return card
        self._flyout("volume", build, btn)

    def _watch_audio(self):
        """Follow the sound server ("pactl subscribe") instead of polling: the
        volume icon follows the volume keys, and a USB sound card that is
        plugged in is announced."""
        try:
            proc = Gio.Subprocess.new(["pactl", "subscribe"], Gio.SubprocessFlags.STDOUT_PIPE
                                      | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return False
        self._audio_proc = proc
        stream = Gio.DataInputStream.new(proc.get_stdout_pipe())
        self._audio_sinks = {o.name: o.label for o in audio.outputs() if o.backend == "pulse"}

        def on_line(st, res):
            try:
                line, _n = st.read_line_finish_utf8(res)
            except GLib.Error:
                line = None
            if line is None:
                # server gone (restart): try again later
                GLib.timeout_add_seconds(5, self._watch_audio)
                return
            if " sink " in line or " server " in line or " card " in line:
                if self._audio_timer:
                    GLib.source_remove(self._audio_timer)
                self._audio_timer = GLib.timeout_add(300, self._audio_changed)
            st.read_line_async(GLib.PRIORITY_LOW, None, on_line)
        stream.read_line_async(GLib.PRIORITY_LOW, None, on_line)
        return False

    def _audio_changed(self):
        self._audio_timer = None
        self._update_volume_icon()
        now = {o.name: o.label for o in audio.outputs() if o.backend == "pulse"}
        if self._audio_sinks is not None:
            for name in set(now) - set(self._audio_sinks):
                self.notes.notify(self._("Dispositivo de áudio conectado"), self._(now[name]), "pionix-settings")
        self._audio_sinks = now
        return False

    def _update_volume_icon(self):
        vol, muted, _o = audio.get()
        if vol is None:
            name, tip = "volume-muted", self._("Sem áudio")
        elif muted or vol == 0:
            name, tip = "volume-muted", self._("Mudo")
        else:
            name, tip = ("volume-high" if vol > 50 else "volume-low"), self._("Volume: {v}%").format(v=vol)
        self.panel.set_tray_icon(self.panel.vol_btn, name, tip)

    # ------------------------------------------------------------ network
    def _net_text(self):
        _ = self._
        kind, iface = net.summary()
        if kind == "offline":
            return kind, _("Sem conexão de rede")
        label = _("Ethernet") if kind == "ethernet" else _("Wi-Fi")
        return kind, _("{kind} conectado ({ip})").format(kind=label, ip=iface["ipv4"])

    def open_network(self, btn):
        _ = self._

        def build(f):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_size_request(340, -1)
            t = Gtk.Label(label=_("Rede"), xalign=0)
            t.get_style_context().add_class("px-title")
            card.pack_start(t, False, False, 0)
            kind, text = self._net_text()
            card.pack_start(Gtk.Label(label=text, xalign=0), False, False, 0)
            for i in net.interfaces():
                k = {"wifi": _("Wi-Fi"), "ethernet": _("Ethernet")}.get(i["kind"], i["kind"])
                state = _("conectado") if i["up"] else _("desconectado")
                l = Gtk.Label(label=f"{i['name']} · {k} · {state}" + (f" · {i['ipv4']}" if i["ipv4"] else ""),
                              xalign=0)
                l.get_style_context().add_class("px-dim")
                card.pack_start(l, False, False, 0)
            card.pack_start(Gtk.Separator(), False, False, 0)
            card.pack_start(layer.item_button(_("Configurações de rede…"),
                                              icons.ui_image("network", 16, self.palette["fg"]),
                                              lambda: (f.dismiss(), util.spawn(["pionix-settings", "--page", "rede"])),
                                              css="px-flat"), False, False, 0)
            return card
        self._flyout("network", build, btn)

    # ------------------------------------------------------------ notifications
    def on_notifications_changed(self):
        if hasattr(self, "panel"):
            self.panel.set_unread(self.notes.unread)

    def open_notifications(self, btn=None):
        _ = self._
        btn = btn or self.panel.bell_btn

        def build(f):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_size_request(380, 420)
            head = Gtk.Box(spacing=8)
            t = Gtk.Label(label=_("Notificações"), xalign=0)
            t.get_style_context().add_class("px-title")
            head.pack_start(t, True, True, 0)
            clear = Gtk.Button(label=_("Limpar tudo"))
            clear.get_style_context().add_class("px-flat")
            head.pack_end(clear, False, False, 0)
            card.pack_start(head, False, False, 0)
            dnd_row = Gtk.Box(spacing=8)
            dnd_row.pack_start(Gtk.Label(label=_("Não perturbe"), xalign=0), True, True, 0)
            sw = Gtk.Switch()
            sw.set_active(bool(self.settings["notifications"].get("dnd")))
            dnd_row.pack_end(sw, False, False, 0)
            card.pack_start(dnd_row, False, False, 0)
            card.pack_start(Gtk.Separator(), False, False, 0)
            lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.add(lst)
            card.pack_start(sc, True, True, 0)

            def fill():
                for c in lst.get_children():
                    c.destroy()
                if not self.notes.history:
                    e = Gtk.Label(label=_("Nenhuma notificação"))
                    e.get_style_context().add_class("px-dim")
                    e.set_vexpand(True)
                    lst.pack_start(e, True, True, 40)
                for n in reversed(self.notes.history):
                    row = Gtk.Box(spacing=10)
                    row.get_style_context().add_class("px-note")
                    row.pack_start(self.notes._icon_widget(n["icon"], 28), False, False, 0)
                    tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                    s = Gtk.Label(label=n["summary"], xalign=0)
                    s.set_line_wrap(True)
                    tb.pack_start(s, False, False, 0)
                    if n["body"]:
                        b = Gtk.Label(label=n["body"], xalign=0)
                        b.get_style_context().add_class("px-body")
                        b.set_line_wrap(True)
                        b.set_max_width_chars(40)
                        tb.pack_start(b, False, False, 0)
                    tm = Gtk.Label(label=time.strftime("%H:%M", time.localtime(n["time"])), xalign=0)
                    tm.get_style_context().add_class("px-dim")
                    tb.pack_start(tm, False, False, 0)
                    row.pack_start(tb, True, True, 0)
                    lst.pack_start(row, False, False, 0)
                lst.show_all()
            fill()
            clear.connect("clicked", lambda *_: (self.notes.clear_history(), fill()))

            def dnd(sw_, _p):
                self.settings["notifications"]["dnd"] = sw_.get_active()
                s2 = config.load()
                s2["notifications"]["dnd"] = sw_.get_active()
                config.save(s2)
                self.panel.set_unread(self.notes.unread)
            sw.connect("notify::active", dnd)
            self.notes.mark_read()
            return card
        self._flyout("notifications", build, btn)

    def _welcome(self):
        _ = self._
        self.notes.notify(_("Bem-vindo ao Pionix OS {v} {s}").format(v=VERSION, s=STAGE),
                          _("Clique no logotipo (ou tecle Super) para abrir os aplicativos. "
                            "Versão experimental: veja as limitações em Configurações > Sobre."),
                          "pionix-about")
        s = config.load()
        s["first_run_done"] = True
        config.save(s)
        return False

    # ------------------------------------------------------------ desktop menus
    def desktop_menu(self, x, y):
        _ = self._
        items = [
            (_("Abrir terminal"), "terminal", lambda: util.spawn(["foot"])),
            (_("Abrir pasta pessoal"), "folder", lambda: util.spawn(["pionix-files"])),
            None,
            (_("Alterar papel de parede…"), "wallpaper",
             lambda: util.spawn(["pionix-settings", "--page", "personalizacao"])),
            (_("Configurações de tela…"), "display", lambda: util.spawn(["pionix-settings", "--page", "tela"])),
            (_("Configurações"), "system", lambda: util.spawn(["pionix-settings"])),
            None,
            (_("Atualizar área de trabalho"), "refresh", self.refresh_desktop),
            (_("Sobre o Pionix OS"), "about", lambda: util.spawn(["pionix-settings", "--page", "sobre"])),
        ]
        self._menu_flyout("desktop-menu", items, x, y)

    def context_menu_for_app(self, app, x, y):
        _ = self._
        self._menu_flyout("app-menu", [(_("Abrir"), "apps", app.launch)], x, y)

    def refresh_desktop(self):
        self.apps = appmod.load_apps(self.settings.get("language", "pt_BR"))
        self.desktop.set_apps(self.apps)
        self.menu.set_apps(self.apps)
        self.desktop.load_wallpaper(force=True)

    # ------------------------------------------------------------ system monitor
    def _first_status(self):
        self._update_volume_icon()
        self._poll_status()
        return False

    def _poll_status(self):
        _ = self._
        kind, text = self._net_text()
        icon = {"ethernet": "ethernet", "wifi": "wifi"}.get(kind, "network-offline")
        self.panel.set_tray_icon(self.panel.net_btn, icon, text)
        if self._net_state is not None and kind != self._net_state:
            if kind == "offline":
                self.notes.notify(_("Rede desconectada"), text, "pionix-settings")
            else:
                self.notes.notify(_("Rede conectada"), text, "pionix-settings")
        self._net_state = kind

        usb = {d["bus"]: d for d in sysinfo.usb_devices() if not d["hub"]}
        if self._usb is not None:
            for bus in set(usb) - set(self._usb):
                d = usb[bus]
                self.notes.notify(_("Dispositivo USB conectado"),
                                  d["product"] or f"{d['vendor']}:{d['product_id']}", "pionix-files")
            for bus in set(self._usb) - set(usb):
                d = self._usb[bus]
                self.notes.notify(_("Dispositivo USB removido"),
                                  d["product"] or f"{d['vendor']}:{d['product_id']}", "pionix-files")
        self._usb = usb

        t = sysinfo.temperature()
        if t is not None and t >= 80 and time.time() - self._temp_warned > 600:
            self._temp_warned = time.time()
            self.notes.notify(_("Temperatura alta"),
                              _("A CPU está a {t:.0f} °C. O desempenho pode ser reduzido.").format(t=t),
                              "pionix-monitor", urgency=2)
        uv = sysinfo.undervoltage()
        if uv and not self._uv_warned:
            self._uv_warned = True
            self.notes.notify(_("Alimentação insuficiente"),
                              _("Subtensão detectada. Use uma fonte de {p}.").format(p=_(sysinfo.psu_text())),
                              "pionix-power", urgency=2)
        return True

    def quit(self):
        self.toplevels.stop()
        self.app.quit()


class ShellApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.shell = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if self.shell is None:
            if not GtkLayerShell.is_supported():
                print("pionix-shell: the compositor does not support wlr-layer-shell", file=sys.stderr)
                self.release()
                return 1
            self.shell = Shell(self)
            if not args:
                return 0
        sh = self.shell
        for a in args:
            if a == "--menu":
                sh.toggle_menu()
            elif a == "--search":
                sh.toggle_menu(search=True)
            elif a == "--power":
                sh.open_power()
            elif a == "--notifications":
                sh.open_notifications()
            elif a == "--restart":
                # exec the script itself (not "python3 script"): the kernel then
                # names the process "pionix-shell", the name pionix-memguard
                # protects from the OOM killer
                GLib.idle_add(lambda: os.execv("/usr/bin/pionix-shell", ["/usr/bin/pionix-shell"]))
            elif a == "--quit":
                sh.quit()
            elif a == "--notify-test":
                sh.notes.notify("Pionix", sh._("Notificação de teste"), "pionix-about")
        return 0


def main():
    if not os.environ.get("WAYLAND_DISPLAY"):
        print("pionix-shell: WAYLAND_DISPLAY is not set (run inside the Pionix session)", file=sys.stderr)
        return 1
    return ShellApp().run(sys.argv)
