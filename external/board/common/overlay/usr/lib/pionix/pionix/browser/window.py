# SPDX-License-Identifier: MIT
"""Pionix Browser: browser window and tabs."""

import ipaddress
import json
import os
import re
import secrets
import time
from urllib.parse import quote_plus, urlsplit

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, WebKit2  # noqa: E402

from .. import config, icons  # noqa: E402
from . import engine, pages, store  # noqa: E402

TEST_LOG = os.environ.get("PIONIX_BROWSER_TEST_LOG")
SCHEMES = ("http://", "https://", "file://", "about:", "data:", "pionix:", "blob:")
LOW_MEM_MIB = 160          # unload idle tabs below this much available memory (memory saver)
LOW_MEM_MIB_BIG = 300      # same, boards with more RAM
IDLE_TAB_SECONDS = 20 * 60 # unload background tabs not used for this long


def test_log(event, **kw):
    """Machine-readable events for the automated QEMU tests (off by default)."""
    if not TEST_LOG:
        return
    try:
        with open(TEST_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": round(time.monotonic(), 2), "event": event, **kw}) + "\n")
    except OSError:
        pass


def is_local_host(host):
    """LAN devices (routers, printers, a Raspberry Pi) usually only speak HTTP."""
    if not host:
        return True
    if host in ("localhost",) or host.endswith((".local", ".lan", ".home", ".localdomain")):
        return True
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return "." not in host


def typed_to_uri(text, prefs):
    """Address bar text -> URI: a URL, a host name or a web search."""
    t = text.strip()
    if not t:
        return None
    if t.lower().startswith(SCHEMES) or t.lower().startswith("view-source:"):
        return t
    hostlike = re.match(r"^(\[[0-9a-fA-F:]+\]|[\w.-]+)(:\d+)?(/.*)?$", t)
    if hostlike and " " not in t and ("." in hostlike.group(1) or hostlike.group(1) == "localhost"
                                       or hostlike.group(2)):
        host = hostlike.group(1)
        return ("http://" if is_local_host(host) else "https://") + t
    _label, url, _home = store.SEARCH_ENGINES[prefs["search_engine"]]
    return url.replace("{q}", quote_plus(t))


class Tab:
    """One browser tab: a WebKitWebView (or nothing while suspended)."""

    def __init__(self, win, view=None, uri=None, title=None):
        self.win = win
        self.uri = uri or ""
        self.title = title or ""
        self.view = None
        self.last_used = time.monotonic()
        self.tokens = {}          # one-time tokens of this tab's error pages
        self.upgraded = None      # original http:// URI when we upgraded to https://
        # internal error pages: WebKit reports the failed load's end (with the
        # previous address) before the error page loads, so arm in two steps
        self.alt_pending = False  # error page requested, its load not started yet
        self.alt_loading = False  # the error page is loading
        self.cancel_retry = {}  # address -> time of the last retry after a cancelled handshake
        self.showing_error = False  # the tab shows an internal error page
        self.box = Gtk.Overlay()
        self.hover = Gtk.Label(xalign=0)
        self.hover.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.hover.set_max_width_chars(80)
        self.hover.get_style_context().add_class("px-link-hover")
        self.hover.set_halign(Gtk.Align.START)
        self.hover.set_valign(Gtk.Align.END)
        self.hover.set_no_show_all(True)
        self.placeholder = Gtk.Label(label="")
        self.box.add(self.placeholder)
        self.box.add_overlay(self.hover)
        self.box.set_overlay_pass_through(self.hover, True)
        # tab label: icon/spinner + title + close button
        self.label_box = Gtk.Box(spacing=6)
        self.spinner = Gtk.Spinner()
        self.icon = icons.ui_image("globe", 14, win.pal["fg_dim"])
        self.label = Gtk.Label(label=self.title or win._("Nova aba"), xalign=0)
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_width_chars(14)
        self.label.set_max_width_chars(22)
        close = Gtk.Button()
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.add(icons.ui_image("close", 12, win.pal["fg_dim"]))
        close.set_tooltip_text(win._("Fechar aba (Ctrl+W)"))
        close.get_style_context().add_class("px-tab-close")
        close.connect("clicked", lambda *_: win.close_tab(self))
        for w in (self.spinner, self.icon, self.label):
            self.label_box.pack_start(w, False, False, 0)
        self.label_box.pack_start(close, False, False, 0)
        self.label_box.show_all()
        self.spinner.hide()
        # middle click on the tab closes it
        ev = Gtk.EventBox()
        ev.add(self.label_box)
        ev.connect("button-press-event", self._tab_click)
        ev.show_all()
        self.tab_widget = ev
        if view is not None:
            self.attach(view)

    def _tab_click(self, _w, event):
        if event.button == 2:
            self.win.close_tab(self)
            return True
        return False

    # ----------------------------------------------------------------- view
    def attach(self, view):
        self.view = view
        for c in self.box.get_children():
            if c is not self.hover:
                self.box.remove(c)
        self.box.add(view)
        view.show()
        self.win.connect_view(self, view)

    def ensure_loaded(self):
        """Recreate the web view of a suspended tab and load its address."""
        if self.view is not None:
            return
        view = self.win.new_view()
        self.attach(view)
        if self.uri:
            self.win.load(self, self.uri)

    def suspend(self):
        """Free the page's memory; the tab keeps its address and title."""
        if self.view is None:
            return
        uri = self.view.get_uri()
        if uri and not uri.startswith("pionix:"):
            self.uri = uri
        self.title = self.view.get_title() or self.title
        v, self.view = self.view, None
        self.box.remove(v)
        v.destroy()
        self.placeholder = Gtk.Label(label=self.win._("Aba suspensa para economizar memória"))
        self.box.add(self.placeholder)
        self.placeholder.show()
        self.icon.set_opacity(0.4)
        test_log("tab-suspended", uri=self.uri)

    def set_title(self, title):
        self.title = title
        self.label.set_text(title or self.win._("Nova aba"))
        self.label_box.set_tooltip_text(title)


class BrowserWindow(Gtk.ApplicationWindow):
    def __init__(self, app, private=False):
        super().__init__(application=app)
        self.app = app
        self._ = app._
        _ = self._
        self.private = private
        self.prefs = app.prefs
        self.history = app.history if not private else store.History(enabled=False)
        self.bookmarks = app.bookmarks
        self.pal = config.palette(app.s)
        self.ctx = app.private_context() if private else app.context
        self.low = engine.low_memory_profile(self.prefs)
        self.tabs = []
        self.http_ok = set()      # hosts the user chose to open over plain HTTP
        self.is_fullscreen = False
        self.set_default_size(1180, 760)
        self.set_icon_name("pionix-browser")
        self.get_style_context().add_class("px-browser")
        if private:
            self.get_style_context().add_class("px-private")

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)
        # ---------------------------------------------------------- toolbar
        self.toolbar = Gtk.Box(spacing=4)
        self.toolbar.get_style_context().add_class("px-browser-bar")
        for m in ("top", "bottom", "start", "end"):
            getattr(self.toolbar, f"set_margin_{m}")(6)
        self.b_back = self._icon_button("go-back", _("Voltar (Alt+←)"), lambda: self.cur_view_do("go_back"))
        self.b_fwd = self._icon_button("go-forward", _("Avançar (Alt+→)"), lambda: self.cur_view_do("go_forward"))
        self.b_reload = self._icon_button("refresh", _("Recarregar (F5)"), self.reload_or_stop)
        self.b_home = self._icon_button("home", _("Página inicial"), self.go_home)
        for b in (self.b_back, self.b_fwd, self.b_reload, self.b_home):
            self.toolbar.pack_start(b, False, False, 0)
        if private:
            tag = Gtk.Box(spacing=4)
            tag.pack_start(icons.ui_image("browser-private", 16, "#FFFFFF"), False, False, 0)
            tag.pack_start(Gtk.Label(label=_("Privado")), False, False, 0)
            tag.get_style_context().add_class("px-private-tag")
            self.toolbar.pack_start(tag, False, False, 4)
        self.entry = Gtk.Entry()
        self.entry.get_style_context().add_class("px-address")
        self.entry.set_placeholder_text(_("Pesquise ou digite um endereço"))
        self.entry.connect("activate", self._entry_activate)
        self.entry.connect("icon-press", self._entry_icon)
        self.entry.connect("focus-in-event", lambda e, _ev: GLib.idle_add(lambda: (e.select_region(0, -1), False)[1]))
        self._setup_completion()
        self.toolbar.pack_start(self.entry, True, True, 6)
        self.b_downloads = self._icon_button("download", _("Downloads (Ctrl+J)"), app.show_downloads)
        self.toolbar.pack_start(self.b_downloads, False, False, 0)
        menu_b = Gtk.MenuButton()
        menu_b.add(icons.ui_image("menu", 16, self.pal["fg"]))
        menu_b.set_tooltip_text(_("Menu"))
        menu_b.set_menu_model(self._menu_model())
        self.toolbar.pack_start(menu_b, False, False, 0)
        root.pack_start(self.toolbar, False, False, 0)

        # ---------------------------------------------------------- tabs
        self.nb = Gtk.Notebook()
        self.nb.set_scrollable(True)
        self.nb.set_show_border(False)
        self.nb.get_style_context().add_class("px-tabs")
        newtab = self._icon_button("plus", _("Nova aba (Ctrl+T)"), lambda: self.new_tab(select=True))
        newtab.show_all()
        self.nb.set_action_widget(newtab, Gtk.PackType.END)
        self.nb.connect("switch-page", self._switch_page)
        self.nb.connect("page-reordered", lambda *_: self.save_session())
        root.pack_start(self.nb, True, True, 0)

        # ---------------------------------------------------------- find bar
        self.findbar = Gtk.SearchBar()
        fb = Gtk.Box(spacing=6)
        self.find_entry = Gtk.SearchEntry()
        self.find_entry.set_placeholder_text(_("Localizar na página"))
        self.find_entry.connect("search-changed", lambda e: self._find(e.get_text()))
        self.find_entry.connect("activate", lambda *_: self._find_next())
        self.find_entry.connect("stop-search", lambda *_: self.findbar.set_search_mode(False))
        self.find_status = Gtk.Label(label="")
        fb.pack_start(self.find_entry, False, False, 0)
        fb.pack_start(self._icon_button("go-back", _("Anterior"), lambda: self._find_next(back=True)), False, False, 0)
        fb.pack_start(self._icon_button("go-forward", _("Próximo"), self._find_next), False, False, 0)
        fb.pack_start(self.find_status, False, False, 6)
        self.findbar.add(fb)
        self.findbar.connect_entry(self.find_entry)
        self.findbar.connect("notify::search-mode-enabled", self._find_mode)
        root.pack_start(self.findbar, False, False, 0)

        self._install_actions()
        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key)
        self.connect("window-state-event", self._on_state)
        GLib.timeout_add_seconds(15, self._memory_watch)
        root.show_all()

    # ================================================================ helpers
    def _icon_button(self, icon, tip, cb):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        img = icons.ui_image(icon, 16, self.pal["fg"])
        b.add(img)
        b.img_name = icon
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *_: cb())
        return b

    def _set_button_icon(self, b, icon):
        if getattr(b, "img_name", None) == icon:
            return
        b.img_name = icon
        icons.set_ui_image(b.get_child(), icon, 16, self.pal["fg"])

    def cur_tab(self):
        n = self.nb.get_current_page()
        return self.tabs[n] if 0 <= n < len(self.tabs) else None

    def cur_view(self):
        t = self.cur_tab()
        return t.view if t else None

    def cur_view_do(self, method, *args):
        v = self.cur_view()
        if v is not None:
            getattr(v, method)(*args)

    def tab_of(self, view):
        for t in self.tabs:
            if t.view is view:
                return t
        return None

    # ================================================================ views
    def new_view(self, related=None):
        settings = self.app.settings_for(self.private)
        ucm = self.app.ucm
        if related is not None:
            view = WebKit2.WebView(related_view=related, settings=settings, user_content_manager=ucm)
        elif self.low and self.tabs and any(t.view for t in self.tabs):
            # memory saver: every tab of the window shares one web process
            first = next(t.view for t in self.tabs if t.view)
            view = WebKit2.WebView(related_view=first, settings=settings, user_content_manager=ucm)
        else:
            view = WebKit2.WebView(web_context=self.ctx, settings=settings, user_content_manager=ucm)
        view.set_zoom_level(float(self.prefs["zoom"]))
        return view

    def connect_view(self, tab, view):
        view.connect("notify::title", self._on_title)
        view.connect("notify::uri", self._on_uri)
        view.connect("notify::estimated-progress", self._on_progress)
        view.connect("load-changed", self._on_load_changed)
        view.connect("load-failed", self._on_load_failed)
        view.connect("load-failed-with-tls-errors", self._on_tls_error)
        view.connect("decide-policy", self._on_decide_policy)
        view.connect("create", self._on_create)
        view.connect("close", lambda v: self.close_tab(self.tab_of(v)))
        view.connect("enter-fullscreen", lambda v: (self.set_page_fullscreen(True), False)[1])
        view.connect("leave-fullscreen", lambda v: (self.set_page_fullscreen(False), False)[1])
        view.connect("mouse-target-changed", self._on_mouse_target)
        view.connect("permission-request", self._on_permission)
        view.connect("web-process-terminated", self._on_crash)

    def new_tab(self, uri=None, select=True, related=None, view=None, title=None, lazy=False, after=None):
        tab = Tab(self, uri=uri, title=title)
        if not lazy:
            tab.attach(view or self.new_view(related))
        else:
            tab.placeholder.set_text(title or uri or "")
            tab.icon.set_opacity(0.4)
        pos = self.tabs.index(after) + 1 if after in self.tabs else len(self.tabs)
        self.tabs.insert(pos, tab)
        self.nb.insert_page(tab.box, tab.tab_widget, pos)
        self.nb.set_tab_reorderable(tab.box, True)
        tab.box.show_all()
        tab.hover.hide()
        if title:
            tab.set_title(title)
        if select:
            self.nb.set_current_page(pos)
        if uri and not lazy and view is None:
            self.load(tab, uri)
        elif not uri and not lazy and view is None:
            self.load(tab, self.home_uri())
            GLib.idle_add(lambda: (self.entry.grab_focus(), False)[1])
        self._update_tabs_visibility()
        return tab

    def close_tab(self, tab):
        if tab is None or tab not in self.tabs:
            return
        if len(self.tabs) == 1:
            self.close()
            return
        i = self.tabs.index(tab)
        self.tabs.remove(tab)
        self.nb.remove_page(i)
        if tab.view is not None:
            tab.view.try_close()
            tab.view.destroy()
        tab.box.destroy()
        self._update_tabs_visibility()
        self.save_session()

    def _update_tabs_visibility(self):
        self.nb.set_show_tabs(not self.is_fullscreen)

    def home_uri(self):
        h = self.prefs["homepage"] or "pionix:inicio"
        return h

    def go_home(self):
        t = self.cur_tab()
        if t:
            self.load(t, self.home_uri())

    def load(self, tab, uri):
        if tab is None:
            return
        if tab.view is None:
            tab.attach(self.new_view())
        tab.uri = uri
        tab.upgraded = None
        if uri.startswith("http://") and self._should_upgrade(uri):
            tab.upgraded = uri
            uri = "https://" + uri[len("http://"):]
        tab.view.load_uri(uri)

    def open_uri(self, text, new_tab=False):
        uri = typed_to_uri(text, self.prefs)
        if not uri:
            return
        t = self.cur_tab()
        if new_tab or t is None:
            self.new_tab(uri)
        else:
            self.load(t, uri)
            t.view.grab_focus() if t.view else None

    def _should_upgrade(self, uri):
        if not self.prefs["https_only"]:
            return False
        host = urlsplit(uri).hostname or ""
        return host not in self.http_ok and not is_local_host(host)

    def reload_or_stop(self):
        v = self.cur_view()
        if v is None:
            return
        if v.is_loading():
            v.stop_loading()
        else:
            v.reload()

    # ================================================================ address bar
    def _setup_completion(self):
        self.cstore = Gtk.ListStore(str, str)
        c = Gtk.EntryCompletion()
        c.set_model(self.cstore)
        c.set_match_func(lambda *_a: True)
        c.set_minimum_key_length(2)
        cell = Gtk.CellRendererText()
        cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        c.pack_start(cell, True)
        c.set_cell_data_func(cell, lambda _l, r, m, it, _d: r.set_property(
            "markup", f"{GLib.markup_escape_text(m[it][0])}  <span alpha='60%'>{GLib.markup_escape_text(m[it][1])}</span>"))
        c.connect("match-selected", lambda _c, m, it: (self.open_uri(m[it][1]), True)[1])
        self.entry.set_completion(c)
        self.entry.connect("changed", self._entry_changed)

    def _entry_changed(self, e):
        if not e.has_focus():
            return
        text = e.get_text()
        self.cstore.clear()
        if len(text) < 2:
            return
        seen = set()
        low = text.lower()
        for b in self.bookmarks.items:
            if low in b.get("uri", "").lower() or low in b.get("title", "").lower():
                seen.add(b["uri"])
                self.cstore.append(["★ " + (b.get("title") or b["uri"]), b["uri"]])
        for h in self.history.search(text, 10):
            if h["uri"] not in seen:
                seen.add(h["uri"])
                self.cstore.append([h.get("title") or h["uri"], h["uri"]])

    def _entry_activate(self, e):
        self.open_uri(e.get_text())

    def _entry_icon(self, _e, pos, _event):
        if pos == Gtk.EntryIconPosition.SECONDARY:
            self.toggle_bookmark()
        else:
            self.show_security()

    def update_entry(self, tab):
        if tab is not self.cur_tab():
            return
        _ = self._
        v = tab.view
        uri = (v.get_uri() if v else None) or tab.uri or ""
        if not self.entry.has_focus():
            self.entry.set_text("" if uri.startswith("pionix:inicio") else uri)
        # security indicator
        if uri.startswith("https://") and v is not None:
            ok, _cert, errors = v.get_tls_info()
            if ok and not errors:
                icon, tip, color = "lock", _("Conexão segura (HTTPS, certificado válido)"), self.pal["fg_dim"]
            else:
                icon, tip, color = "lock-warning", _("Certificado com problemas: conexão não confiável"), self.pal["danger"]
        elif uri.startswith("http://"):
            icon, tip, color = "lock-warning", _("Conexão não criptografada (HTTP)"), self.pal["danger"]
        else:
            icon, tip, color = "globe", _("Página interna ou local"), self.pal["fg_dim"]
        self.entry.set_icon_from_pixbuf(Gtk.EntryIconPosition.PRIMARY, icons.ui_pixbuf(icon, 16, color))
        self.entry.set_icon_tooltip_text(Gtk.EntryIconPosition.PRIMARY, tip)
        if uri.startswith(("http://", "https://", "file://")):
            fav = self.bookmarks.has(uri)
            self.entry.set_icon_from_pixbuf(Gtk.EntryIconPosition.SECONDARY,
                                            icons.ui_pixbuf("star-filled" if fav else "star", 16,
                                                            self.pal["accent"] if fav else self.pal["fg_dim"]))
            self.entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY,
                                             _("Remover dos favoritos") if fav else _("Adicionar aos favoritos (Ctrl+D)"))
        else:
            self.entry.set_icon_from_pixbuf(Gtk.EntryIconPosition.SECONDARY, None)
        self.b_back.set_sensitive(bool(v and v.can_go_back()))
        self.b_fwd.set_sensitive(bool(v and v.can_go_forward()))
        self._set_button_icon(self.b_reload, "close" if v and v.is_loading() else "refresh")
        title = tab.title or uri or _("Nova aba")
        name = _("Pionix Browser")
        self.set_title((name if title in (name, _("Navegação privada")) else f"{title} — {name}")
                       + (f" ({_('Privado')})" if self.private else ""))

    def show_security(self):
        _ = self._
        v = self.cur_view()
        if v is None:
            return
        uri = v.get_uri() or ""
        pop = Gtk.Popover(relative_to=self.entry)
        pop.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(12)
        host = urlsplit(uri).hostname or uri
        box.pack_start(Gtk.Label(label=host, xalign=0, selectable=True), False, False, 0)
        if uri.startswith("https://"):
            ok, cert, errors = v.get_tls_info()
            if ok and cert is not None:
                good = not errors
                box.pack_start(Gtk.Label(label=_("Conexão segura") if good else _("Conexão NÃO segura"), xalign=0),
                               False, False, 0)
                for k, label in (("subject-name", _("Emitido para")), ("issuer-name", _("Emitido por"))):
                    try:
                        val = cert.get_property(k)
                    except TypeError:
                        val = None
                    if val:
                        l = Gtk.Label(label=f"{label}: {val}", xalign=0, selectable=True)
                        l.set_line_wrap(True)
                        l.set_max_width_chars(56)
                        box.pack_start(l, False, False, 0)
                try:
                    exp = cert.get_property("not-valid-after")
                    if exp:
                        box.pack_start(Gtk.Label(label=_("Válido até: {d}").format(d=exp.format("%d/%m/%Y")), xalign=0),
                                       False, False, 0)
                except TypeError:
                    pass
        elif uri.startswith("http://"):
            box.pack_start(Gtk.Label(label=_("Os dados desta página trafegam sem criptografia. Não digite senhas aqui."),
                                     xalign=0, wrap=True, max_width_chars=48), False, False, 0)
        else:
            box.pack_start(Gtk.Label(label=_("Página interna do Pionix Browser ou arquivo local."), xalign=0),
                           False, False, 0)
        pop.add(box)
        box.show_all()
        pop.popup()

    # ================================================================ view signals
    def _on_title(self, view, _p):
        t = self.tab_of(view)
        if t is None:
            return
        title = view.get_title() or ""
        t.set_title(title)
        if not t.showing_error:
            self.history.set_title(view.get_uri(), title)
        self.update_entry(t)
        test_log("title", uri=view.get_uri(), title=title, private=self.private)

    def _on_uri(self, view, _p):
        t = self.tab_of(view)
        if t:
            u = view.get_uri()
            if u and not u.startswith(("data:", "about:")):
                t.uri = u
            self.update_entry(t)

    def _on_progress(self, view, _p):
        t = self.tab_of(view)
        if t is self.cur_tab():
            p = view.get_estimated_progress()
            self.entry.set_progress_fraction(0 if p >= 1.0 else p)

    def _on_load_changed(self, view, event):
        t = self.tab_of(view)
        if t is None:
            return
        if event == WebKit2.LoadEvent.STARTED:
            t.alt_loading = t.alt_pending
            t.showing_error = t.alt_pending
            t.alt_pending = False
            t.spinner.show()
            t.spinner.start()
            t.icon.hide()
        elif event == WebKit2.LoadEvent.FINISHED:
            t.spinner.stop()
            t.spinner.hide()
            t.icon.show()
            t.icon.set_opacity(1.0)
            uri = view.get_uri() or ""
            if t is self.cur_tab():
                self.entry.set_progress_fraction(0)
            if t.alt_pending:
                pass   # end of the failed load itself: not a visit
            elif uri and t.alt_loading:
                # an error page (certificate, network, crash): not a visit
                t.alt_loading = False
                test_log("error-page", uri=uri, private=self.private)
            elif uri:
                self.history.add(uri, view.get_title())
                self.save_session()
                ok, _c, errors = view.get_tls_info() if uri.startswith("https://") else (False, None, 0)
                test_log("load-finished", uri=uri, title=view.get_title(), tls_ok=bool(ok and not errors),
                         private=self.private)
        self.update_entry(t)

    def _on_load_failed(self, view, _event, uri, error):
        t = self.tab_of(view)
        if t is None:
            return False
        if error.matches(WebKit2.network_error_quark(), WebKit2.NetworkError.CANCELLED) or \
           error.matches(WebKit2.policy_error_quark(), WebKit2.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE):
            return False   # user stop / page became a download
        _ = self._
        test_log("load-failed", uri=uri, error=error.message)
        # libsoup/GnuTLS sometimes end a handshake with a rejected certificate as
        # G_IO_ERROR_CANCELLED instead of a TLS error: load the address once more,
        # which then reports the certificate problem (or loads normally)
        now = GLib.get_monotonic_time()
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.CANCELLED) and uri.startswith("https://") \
                and now - t.cancel_retry.get(uri, -60_000_000) > 30_000_000:
            t.cancel_retry[uri] = now   # at most one retry per address every 30 s
            test_log("load-retry", uri=uri)
            GLib.timeout_add(300, lambda: (view.load_uri(uri), False)[1])
            return True
        if t.upgraded and uri.startswith("https://"):
            # the site does not answer over HTTPS: offer plain HTTP explicitly
            token = secrets.token_hex(16)
            t.tokens[token] = ("http", t.upgraded)
            html = pages.error_page(_, self.pal, uri,
                                    _("Este site não respondeu pela conexão segura (HTTPS)."),
                                    error.message).replace(
                "</div></main>",
                f'<p><a class="btn ghost" href="pionix:continuar?t={token}">'
                f'{GLib.markup_escape_text(_("Abrir pela conexão não segura (HTTP)"))}</a></p></div></main>')
            self._show_alt(t, view, html, uri)
            return True
        msg = _("Verifique a conexão com a internet (cabo de rede ou Wi-Fi) e o endereço digitado.")
        if "resolve" in error.message.lower() or "resolv" in error.message.lower():
            msg = _("O endereço não foi encontrado. Verifique se está correto e se há conexão com a internet.")
        elif "refused" in error.message.lower():
            msg = _("O servidor recusou a conexão.")
        elif "timed out" in error.message.lower() or "timeout" in error.message.lower():
            msg = _("O servidor demorou demais para responder.")
        self._show_alt(t, view, pages.error_page(_, self.pal, uri, msg, error.message), uri)
        return True

    def _show_alt(self, tab, view, html, uri):
        """Show an internal page in place of a failed one (not added to the history)."""
        if tab is not None:
            tab.alt_pending = True
        view.load_alternate_html(html, uri, None)

    def _on_tls_error(self, view, uri, cert, errors):
        t = self.tab_of(view)
        _ = self._
        F = Gio.TlsCertificateFlags
        reasons = []
        for flag, text in ((F.UNKNOWN_CA, _("O certificado não foi emitido por uma autoridade confiável.")),
                           (F.BAD_IDENTITY, _("O certificado pertence a outro site.")),
                           (F.NOT_ACTIVATED, _("O certificado ainda não é válido (data futura).")),
                           (F.EXPIRED, _("O certificado expirou.")),
                           (F.REVOKED, _("O certificado foi revogado.")),
                           (F.INSECURE, _("O certificado usa um algoritmo inseguro.")),
                           (F.GENERIC_ERROR, _("Erro desconhecido no certificado."))):
            if errors & flag:
                reasons.append(text)
        clock = bool(errors & (F.NOT_ACTIVATED | F.EXPIRED))
        token = secrets.token_hex(16)
        if t is not None:
            t.tokens[token] = ("tls", uri, cert)
        test_log("tls-error", uri=uri, flags=int(errors), reasons=reasons)
        self._show_alt(t, view, pages.tls_page(_, self.pal, uri, reasons, f"pionix:continuar?t={token}", clock),
                       uri)
        return True

    def _on_decide_policy(self, view, decision, kind):
        T = WebKit2.PolicyDecisionType
        if kind == T.RESPONSE:
            if not decision.is_mime_type_supported() and decision.is_main_frame_main_resource():
                decision.download()
                return True
            return False
        if kind not in (T.NAVIGATION_ACTION, T.NEW_WINDOW_ACTION):
            return False
        action = decision.get_navigation_action()
        uri = action.get_request().get_uri() or ""
        t = self.tab_of(view)
        if uri.startswith("pionix:continuar"):
            decision.ignore()
            self._continue_token(t, uri)
            return True
        # middle click or Ctrl+click on a link: open it in a background tab
        if action.get_navigation_type() == WebKit2.NavigationType.LINK_CLICKED and uri:
            button = action.get_mouse_button()
            mods = action.get_modifiers()
            if button == 2 or (button == 1 and mods & Gdk.ModifierType.CONTROL_MASK):
                decision.ignore()
                self.new_tab(uri, select=False, after=t)
                return True
        return False

    def _continue_token(self, tab, uri):
        token = uri.split("t=", 1)[-1]
        entry = tab.tokens.pop(token, None) if tab else None
        if entry is None:
            return   # unknown or reused token: ignore (a page cannot fake it)
        if entry[0] == "tls":
            _kind, failed_uri, cert = entry
            host = urlsplit(failed_uri).hostname
            self.ctx.allow_tls_certificate_for_host(cert, host)
            test_log("tls-exception", host=host)
            tab.view.load_uri(failed_uri)
        elif entry[0] == "http":
            http_uri = entry[1]
            self.http_ok.add(urlsplit(http_uri).hostname or "")
            tab.upgraded = None
            tab.view.load_uri(http_uri)

    def _on_create(self, view, _action):
        t = self.tab_of(view)
        new = self.new_view(related=view)
        self.new_tab(view=new, select=True, after=t)
        return new

    def _on_mouse_target(self, view, hit, _mods):
        t = self.tab_of(view)
        if t is None:
            return
        if hit.context_is_link() and hit.get_link_uri():
            t.hover.set_text(hit.get_link_uri())
            t.hover.show()
        else:
            t.hover.hide()

    def _on_permission(self, view, request):
        _ = self._
        host = urlsplit(view.get_uri() or "").hostname or ""
        if isinstance(request, WebKit2.NotificationPermissionRequest):
            request.deny()
            return True
        what = {
            WebKit2.GeolocationPermissionRequest: _("saber sua localização"),
            WebKit2.UserMediaPermissionRequest: _("usar a câmera ou o microfone"),
            WebKit2.PointerLockPermissionRequest: _("capturar o ponteiro do mouse"),
        }
        text = None
        for cls, desc in what.items():
            if isinstance(request, cls):
                text = desc
        if text is None:
            request.deny()
            return True
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.NONE,
                              text=_("{h} quer {w}.").format(h=host, w=text))
        d.add_button(_("Bloquear"), Gtk.ResponseType.NO)
        d.add_button(_("Permitir"), Gtk.ResponseType.YES)
        r = d.run()
        d.destroy()
        (request.allow if r == Gtk.ResponseType.YES else request.deny)()
        return True

    def _on_crash(self, view, reason):
        t = self.tab_of(view)
        _ = self._
        R = WebKit2.WebProcessTerminationReason
        if reason == R.EXCEEDED_MEMORY_LIMIT:
            msg = _("A página usou memória demais e foi encerrada para o sistema continuar respondendo.")
        elif reason == R.TERMINATED_BY_API:
            return
        else:
            msg = _("O processo da página terminou de forma inesperada.")
        uri = (t.uri if t else "") or view.get_uri() or ""
        test_log("web-process-terminated", uri=uri, reason=int(reason))
        GLib.idle_add(lambda: (self._show_alt(t, view, pages.crash_page(_, self.pal, uri, msg), uri), False)[1])

    # ================================================================ fullscreen
    def set_page_fullscreen(self, on):
        self.is_fullscreen = on
        self.toolbar.set_visible(not on)
        self._update_tabs_visibility()
        (self.fullscreen if on else self.unfullscreen)()

    def toggle_fullscreen(self):
        self.set_page_fullscreen(not self.is_fullscreen)

    def _on_state(self, _w, event):
        full = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)
        if not full and self.is_fullscreen:
            self.is_fullscreen = False
            self.toolbar.show()
            self._update_tabs_visibility()
        return False

    # ================================================================ find
    def _find_mode(self, bar, _p):
        if not bar.get_search_mode():
            v = self.cur_view()
            if v:
                v.get_find_controller().search_finish()
            self.find_status.set_text("")

    def _find(self, text):
        v = self.cur_view()
        if v is None:
            return
        fc = v.get_find_controller()
        if not text:
            fc.search_finish()
            self.find_status.set_text("")
            return
        if not getattr(v, "_px_find_hooked", False):
            fc.connect("found-text", lambda _f, n: self.find_status.set_text(
                self._("{n} resultado(s)").format(n=n)))
            fc.connect("failed-to-find-text", lambda _f: self.find_status.set_text(self._("Nada encontrado")))
            v._px_find_hooked = True
        opts = WebKit2.FindOptions.CASE_INSENSITIVE | WebKit2.FindOptions.WRAP_AROUND
        fc.count_matches(text, opts, 1000)
        fc.search(text, opts, 1000)

    def _find_next(self, back=False):
        v = self.cur_view()
        if v:
            fc = v.get_find_controller()
            (fc.search_previous if back else fc.search_next)()

    # ================================================================ tabs / memory
    def _switch_page(self, _nb, page, num):
        if not (0 <= num < len(self.tabs)):
            return
        t = self.tabs[num]
        t.last_used = time.monotonic()
        if t.view is None:
            GLib.idle_add(lambda: (t.ensure_loaded(), self.update_entry(t), False)[2])
        self.update_entry(t)
        self.save_session()

    def _memory_watch(self):
        if not self.get_visible():
            return False
        cur = self.cur_tab()
        idle = [t for t in self.tabs if t is not cur and t.view is not None and not t.view.is_playing_audio()]
        if not idle:
            return True
        now = time.monotonic()
        # background tabs nobody looked at for a long time give their memory back
        for t in idle:
            if now - t.last_used > IDLE_TAB_SECONDS:
                t.suspend()
        idle = [t for t in idle if t.view is not None]
        if idle and engine.mem_available_mib() < (LOW_MEM_MIB if self.low else LOW_MEM_MIB_BIG):
            min(idle, key=lambda t: t.last_used).suspend()
        return True

    # ================================================================ bookmarks / session
    def toggle_bookmark(self):
        t = self.cur_tab()
        if t is None or t.view is None:
            return
        uri = t.view.get_uri() or ""
        if not uri.startswith(("http://", "https://", "file://")):
            return
        self.bookmarks.toggle(uri, t.view.get_title())
        self.update_entry(t)

    def save_session(self):
        if self.private or not self.prefs["restore_session"] or self is not self.app.main_window():
            return
        tabs = [{"uri": (t.view.get_uri() if t.view else None) or t.uri, "title": t.title} for t in self.tabs]
        tabs = [x for x in tabs if x["uri"] and not x["uri"].startswith(("data:", "about:"))]
        store.Session.save(tabs, max(0, self.nb.get_current_page()))

    def restore_session(self):
        tabs, current = store.Session.load()
        if not tabs:
            return False
        current = min(max(0, current), len(tabs) - 1)
        for i, x in enumerate(tabs):
            if i == current:
                self.new_tab(x["uri"], select=True, title=x.get("title"))
            else:
                self.new_tab(x["uri"], select=False, title=x.get("title"), lazy=True)
        self.nb.set_current_page(current)
        return True

    # ================================================================ actions / keys
    def _menu_model(self):
        _ = self._
        m = Gio.Menu()
        s1 = Gio.Menu()
        s1.append(_("Nova aba"), "win.new-tab")
        s1.append(_("Nova janela"), "app.new-window")
        s1.append(_("Nova janela privada"), "app.new-private")
        m.append_section(None, s1)
        s2 = Gio.Menu()
        s2.append(_("Favoritos"), "app.bookmarks")
        s2.append(_("Histórico"), "app.history")
        s2.append(_("Downloads"), "app.downloads")
        m.append_section(None, s2)
        s3 = Gio.Menu()
        s3.append(_("Ampliar"), "win.zoom-in")
        s3.append(_("Reduzir"), "win.zoom-out")
        s3.append(_("Tamanho normal"), "win.zoom-reset")
        s3.append(_("Localizar na página"), "win.find")
        s3.append(_("Tela cheia"), "win.fullscreen")
        m.append_section(None, s3)
        s4 = Gio.Menu()
        s4.append(_("Configurações e privacidade"), "app.preferences")
        s4.append(_("Sobre o Pionix Browser"), "app.about")
        m.append_section(None, s4)
        return m

    def _install_actions(self):
        acts = {
            "new-tab": lambda: self.new_tab(select=True),
            "close-tab": lambda: self.close_tab(self.cur_tab()),
            "focus-address": lambda: (self.entry.grab_focus(), self.entry.select_region(0, -1)),
            "reload": lambda: self.cur_view_do("reload"),
            "reload-bypass": lambda: self.cur_view_do("reload_bypass_cache"),
            "back": lambda: self.cur_view_do("go_back"),
            "forward": lambda: self.cur_view_do("go_forward"),
            "bookmark": self.toggle_bookmark,
            "find": lambda: self.findbar.set_search_mode(True),
            "fullscreen": self.toggle_fullscreen,
            "zoom-in": lambda: self._zoom(1.1),
            "zoom-out": lambda: self._zoom(1 / 1.1),
            "zoom-reset": lambda: self._zoom(None),
            "next-tab": lambda: self._cycle(1),
            "prev-tab": lambda: self._cycle(-1),
        }
        for name, fn in acts.items():
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, f=fn: f())
            self.add_action(a)

    def _cycle(self, d):
        n = len(self.tabs)
        if n:
            self.nb.set_current_page((self.nb.get_current_page() + d) % n)

    def _zoom(self, factor):
        v = self.cur_view()
        if v is None:
            return
        z = 1.0 if factor is None else max(0.3, min(3.0, v.get_zoom_level() * factor))
        v.set_zoom_level(z)

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.is_fullscreen:
                self.set_page_fullscreen(False)
                return True
            v = self.cur_view()
            if v and v.is_loading():
                v.stop_loading()
                return True
        return False

    def _on_delete(self, *_a):
        self.save_session()
        for t in self.tabs:
            if t.view is not None:
                t.view.try_close()
        return False
