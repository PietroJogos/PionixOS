# SPDX-License-Identifier: MIT
"""Pionix Browser: application (windows, downloads, history, favorites,
preferences). One process serves every window (Gtk.Application is unique on
the session bus), so a second launch only opens a window and the web
processes are shared: important on the 1 GB Raspberry Pi 3 B+."""

import os
import traceback
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gio, GLib, Gtk, Pango, WebKit2  # noqa: E402

from .. import config, icons, livetheme, util  # noqa: E402
from ..i18n import Translator  # noqa: E402
from . import engine, pages, store  # noqa: E402
from .window import BrowserWindow, test_log  # noqa: E402

CSS = """
.px-browser-bar { padding: 0; }
.px-address { border-radius: 18px; padding: 4px 10px; min-height: 30px; }
.px-private .px-browser-bar { background-color: #2B2140; }
.px-private-tag { background-color: #7C5CFF; color: #FFFFFF; border-radius: 12px; padding: 2px 10px; }
.px-link-hover { background-color: rgba(20,27,38,0.88); color: #FFFFFF; padding: 3px 8px;
                 border-radius: 0 8px 0 0; font-size: 90%; }
.px-tab-close { padding: 0; min-height: 18px; min-width: 18px; }
.px-dl-name { font-weight: bold; }
"""


def _unique_path(folder, name):
    name = os.path.basename(name or "") or "download"
    name = name.replace("/", "_").strip(". ") or "download"
    path = os.path.join(folder, name)
    base, ext = os.path.splitext(name)
    n = 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return path


class Download:
    def __init__(self, app, dl):
        self.app = app
        self.dl = dl
        self.path = ""
        self.state = "running"     # running | done | failed | cancelled
        self.error = ""
        self.started = time.time()
        dl.connect("decide-destination", self._decide)
        dl.connect("created-destination", self._created)
        dl.connect("finished", self._finished)
        dl.connect("failed", self._failed)
        dl.connect("notify::estimated-progress", lambda *_: app.downloads_changed(self))

    def _decide(self, dl, suggested):
        folder = self.app.prefs.download_dir()
        self.path = _unique_path(folder, suggested)
        if self.app.prefs["ask_download"]:
            d = Gtk.FileChooserNative.new(self.app._("Salvar arquivo"), self.app.get_active_window(),
                                          Gtk.FileChooserAction.SAVE, None, None)
            d.set_current_folder(folder)
            d.set_current_name(os.path.basename(self.path))
            d.set_do_overwrite_confirmation(True)
            if d.run() != Gtk.ResponseType.ACCEPT:
                dl.cancel()
                return True
            self.path = d.get_filename()
            dl.set_allow_overwrite(True)
        # WebKit2 4.1 (GTK 3) API: the destination is a file:// URI
        dl.set_destination(GLib.filename_to_uri(self.path, None))
        self.app.downloads_changed(self)
        return True

    def _created(self, _dl, dest):
        try:
            self.path = GLib.filename_from_uri(dest)[0]
        except GLib.Error:
            pass

    def _finished(self, _dl):
        if self.state == "running":
            self.state = "done"
            test_log("download-finished", path=self.path, bytes=self.dl.get_received_data_length())
            self.app.notify_download(self)
        self.app.downloads_changed(self)

    def _failed(self, _dl, error):
        if error.matches(WebKit2.download_error_quark(), WebKit2.DownloadError.CANCELLED_BY_USER):
            self.state = "cancelled"
        else:
            self.state = "failed"
            self.error = error.message
        test_log("download-failed", path=self.path, error=error.message)
        self.app.downloads_changed(self)

    @property
    def name(self):
        return os.path.basename(self.path) or self.dl.get_request().get_uri()

    def progress(self):
        return self.dl.get_estimated_progress()


class DownloadsWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(title=app._("Downloads"))
        self.app = app
        _ = app._
        self.set_default_size(560, 420)
        self.set_icon_name("pionix-browser")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(10)
        self.add(box)
        top = Gtk.Box(spacing=6)
        self.folder_label = Gtk.Label(xalign=0)
        self.folder_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        top.pack_start(self.folder_label, True, True, 0)
        b = Gtk.Button(label=_("Abrir pasta"))
        b.connect("clicked", lambda *_: util.spawn(["pionix-files", app.prefs.download_dir()]))
        top.pack_start(b, False, False, 0)
        b = Gtk.Button(label=_("Limpar lista"))
        b.connect("clicked", lambda *_: app.clear_finished_downloads())
        top.pack_start(b, False, False, 0)
        box.pack_start(top, False, False, 0)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list.set_placeholder(Gtk.Label(label=_("Nenhum download nesta sessão.")))
        sw.add(self.list)
        box.pack_start(sw, True, True, 0)
        self.rows = {}
        self.connect("delete-event", lambda w, _e: (w.hide(), True)[1])
        self.refresh()

    def refresh(self):
        self.folder_label.set_text(self.app._("Pasta: {d}").format(d=self.app.prefs.download_dir()))
        for row in self.list.get_children():
            self.list.remove(row)
        self.rows = {}
        for d in reversed(self.app.downloads):
            self._add_row(d)
        self.list.show_all()

    def _add_row(self, d):
        _ = self.app._
        row = Gtk.Box(spacing=8)
        for m in ("top", "bottom"):
            getattr(row, f"set_margin_{m}")(6)
        row.pack_start(icons.ui_image("download", 20, config.palette(self.app.s)["accent"]), False, False, 4)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        name = Gtk.Label(label=d.name, xalign=0)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        name.get_style_context().add_class("px-dl-name")
        bar = Gtk.ProgressBar()
        status = Gtk.Label(xalign=0)
        status.get_style_context().add_class("dim-label")
        col.pack_start(name, False, False, 0)
        col.pack_start(bar, False, False, 0)
        col.pack_start(status, False, False, 0)
        row.pack_start(col, True, True, 0)
        btn = Gtk.Button()
        btn.connect("clicked", lambda *_: self._action(d))
        row.pack_start(btn, False, False, 0)
        self.list.add(row)
        self.rows[d] = (name, bar, status, btn)
        self.update(d)

    def _action(self, d):
        if d.state == "running":
            d.dl.cancel()
        elif d.state == "done" and os.path.exists(d.path):
            util.spawn(["pionix-files", os.path.dirname(d.path)])
        else:
            self.app.restart_download(d)

    def update(self, d):
        if d not in self.rows:
            self.refresh()
            return
        _ = self.app._
        name, bar, status, btn = self.rows[d]
        name.set_text(d.name)
        got = d.dl.get_received_data_length()
        resp = d.dl.get_response()
        total = resp.get_content_length() if resp else 0
        if d.state == "running":
            bar.set_fraction(d.progress())
            size = util.human_bytes(got) + (f" / {util.human_bytes(total)}" if total else "")
            el = max(1.0, time.time() - d.started)
            status.set_text(_("Baixando: {s} ({v}/s)").format(s=size, v=util.human_bytes(int(got / el))))
            btn.set_label(_("Cancelar"))
        elif d.state == "done":
            bar.set_fraction(1.0)
            status.set_text(_("Concluído: {s}").format(s=util.human_bytes(got)))
            btn.set_label(_("Mostrar na pasta"))
        elif d.state == "cancelled":
            status.set_text(_("Cancelado"))
            btn.set_label(_("Tentar de novo"))
        else:
            status.set_text(_("Falhou: {e}").format(e=d.error))
            btn.set_label(_("Tentar de novo"))


class ListWindow(Gtk.Window):
    """History or favorites: searchable list; click opens, buttons remove."""

    def __init__(self, app, kind):
        _ = app._
        super().__init__(title=_("Histórico") if kind == "history" else _("Favoritos"))
        self.app = app
        self.kind = kind
        self.set_default_size(640, 520)
        self.set_icon_name("pionix-browser")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(10)
        self.add(box)
        top = Gtk.Box(spacing=6)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(_("Pesquisar"))
        self.search.connect("search-changed", lambda *_: self.refresh())
        top.pack_start(self.search, True, True, 0)
        if kind == "history":
            b = Gtk.Button(label=_("Limpar histórico"))
            b.get_style_context().add_class("destructive-action")
            b.connect("clicked", self._clear)
            top.pack_start(b, False, False, 0)
        box.pack_start(top, False, False, 0)
        sw = Gtk.ScrolledWindow()
        self.list = Gtk.ListBox()
        self.list.set_activate_on_single_click(True)
        self.list.connect("row-activated", self._open)
        self.list.set_placeholder(Gtk.Label(label=_("Nada por aqui.")))
        sw.add(self.list)
        box.pack_start(sw, True, True, 0)
        self.connect("delete-event", lambda w, _e: (w.hide(), True)[1])
        self.refresh()

    def items(self):
        text = self.search.get_text().strip().lower()
        src = self.app.history.items if self.kind == "history" else self.app.bookmarks.items
        out = []
        for it in src:
            if not text or text in it.get("uri", "").lower() or text in it.get("title", "").lower():
                out.append(it)
            if len(out) >= 400:
                break
        return out

    def refresh(self):
        _ = self.app._
        for r in self.list.get_children():
            self.list.remove(r)
        for it in self.items():
            row = Gtk.ListBoxRow()
            row.uri = it["uri"]
            h = Gtk.Box(spacing=8)
            for m in ("top", "bottom", "start", "end"):
                getattr(h, f"set_margin_{m}")(4)
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t = Gtk.Label(label=it.get("title") or it["uri"], xalign=0)
            t.set_ellipsize(Pango.EllipsizeMode.END)
            u = Gtk.Label(label=it["uri"], xalign=0)
            u.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            u.get_style_context().add_class("dim-label")
            col.pack_start(t, False, False, 0)
            col.pack_start(u, False, False, 0)
            h.pack_start(col, True, True, 0)
            if self.kind == "history" and it.get("time"):
                lt = time.localtime(it["time"])
                h.pack_start(Gtk.Label(label=f"{self.app.tr.short_date(lt)} {lt.tm_hour:02d}:{lt.tm_min:02d}"),
                             False, False, 0)
            rm = Gtk.Button()
            rm.set_relief(Gtk.ReliefStyle.NONE)
            rm.add(icons.ui_image("trash", 16, config.palette(self.app.s)["fg_dim"]))
            rm.set_tooltip_text(_("Remover"))
            rm.connect("clicked", lambda _b, uri=it["uri"]: self._remove(uri))
            h.pack_start(rm, False, False, 0)
            row.add(h)
            self.list.add(row)
        self.list.show_all()

    def _open(self, _l, row):
        self.app.open_in_window(row.uri)

    def _remove(self, uri):
        (self.app.history if self.kind == "history" else self.app.bookmarks).remove(uri)
        self.refresh()

    def _clear(self, *_a):
        _ = self.app._
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.OK_CANCEL, text=_("Apagar todo o histórico?"))
        d.format_secondary_text(_("Os endereços visitados serão removidos. Favoritos e downloads não são afetados."))
        if d.run() == Gtk.ResponseType.OK:
            self.app.history.clear()
            self.refresh()
        d.destroy()


class PrefsWindow(Gtk.Window):
    def __init__(self, app):
        _ = app._
        super().__init__(title=_("Configurações do navegador"))
        self.app = app
        p = app.prefs
        self.set_default_size(560, 640)
        self.set_icon_name("pionix-browser")
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.add(sw)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(16)
        sw.add(box)
        self.box = box

        self._head(_("Pesquisa e página inicial"))
        self._combo(_("Mecanismo de pesquisa"), "search_engine",
                    [(k, v[0]) for k, v in store.SEARCH_ENGINES.items()])
        home = Gtk.Entry()
        home.set_text("" if p["homepage"] == "pionix:inicio" else p["homepage"])
        home.set_placeholder_text(_("Página inicial do Pionix"))
        home.connect("changed", lambda e: self._set("homepage", e.get_text().strip() or "pionix:inicio"))
        self._row(_("Página inicial (endereço)"), home)
        self._switch(_("Reabrir as abas da última sessão"), "restore_session")

        self._head(_("Privacidade e segurança"))
        self._combo(_("Cookies"), "cookies", [("no-third-party", _("Bloquear cookies de terceiros (recomendado)")),
                                              ("all", _("Permitir todos")), ("none", _("Bloquear todos"))])
        self._switch(_("Prevenção inteligente de rastreamento"), "tracking_prevention")
        self._switch(_("Usar HTTPS sempre que possível"), "https_only")
        self._switch(_("Bloquear janelas pop-up"), "block_popups")
        self._switch(_("Permitir JavaScript"), "javascript")
        self._switch(_("Guardar histórico de navegação"), "remember_history")
        note = Gtk.Label(label=_("Câmera, microfone e localização sempre pedem sua permissão. Notificações de sites "
                                 "são bloqueadas. Certificados HTTPS são validados com a lista de autoridades da "
                                 "Mozilla."), xalign=0, wrap=True, max_width_chars=60)
        note.get_style_context().add_class("dim-label")
        box.pack_start(note, False, False, 0)
        clear = Gtk.Box(spacing=6)
        for label, what in ((_("Limpar cache"), {"cache"}),
                            (_("Limpar cookies e dados de sites"), {"cookies"}),
                            (_("Limpar tudo"), {"all"})):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _b, w=what: self._clear(w))
            clear.pack_start(b, False, False, 0)
        box.pack_start(clear, False, False, 4)
        self.clear_status = Gtk.Label(xalign=0)
        box.pack_start(self.clear_status, False, False, 0)

        self._head(_("Desempenho e memória"))
        self._combo(_("Economia de memória"), "memory_saver",
                    [("auto", _("Automática ({m} MB de RAM)").format(m=engine.mem_total_mib())),
                     ("on", _("Ligada: abas compartilham um processo")), ("off", _("Desligada"))])
        self._combo(_("Aceleração gráfica (GPU)"), "acceleration",
                    [("auto", _("Automática")), ("on", _("Ligada")), ("off", _("Desligada"))])
        self._head(_("Vídeo"))
        self._combo(_("Qualidade máxima de vídeo"), "video_quality",
                    [("auto", _("Automática ({q})").format(q="480p" if engine.light_profile() else "1080p")),
                     ("480", "480p"), ("720", "720p"), ("1080", "1080p"), ("max", _("Sem limite"))])
        self._combo(_("Formatos de vídeo"), "video_codecs",
                    [("auto", _("Preferir H.264 (mais leve no Raspberry Pi)")),
                     ("all", _("Todos (VP9 e AV1 decodificados pelo processador)"))])
        dev = engine.hw_video_decoder()
        self._combo(_("Decodificação de vídeo por hardware"), "hw_video",
                    [("auto", _("Automática ({d})").format(d=dev or _("não disponível"))),
                     ("on", _("Ligada")), ("off", _("Desligada"))])
        perf = Gtk.Label(label=_("Mudanças de memória, GPU e vídeo valem ao reabrir o navegador."), xalign=0)
        perf.get_style_context().add_class("dim-label")
        box.pack_start(perf, False, False, 0)

        self._head(_("Downloads"))
        fc = Gtk.FileChooserButton(title=_("Pasta de downloads"), action=Gtk.FileChooserAction.SELECT_FOLDER)
        fc.set_filename(p.download_dir())
        fc.connect("file-set", lambda b: self._set("download_dir", b.get_filename() or ""))
        self._row(_("Salvar em"), fc)
        self._switch(_("Perguntar onde salvar cada arquivo"), "ask_download")
        self.connect("delete-event", lambda w, _e: (w.hide(), True)[1])
        box.show_all()

    def _head(self, text):
        l = Gtk.Label(xalign=0)
        l.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
        l.set_margin_top(10)
        self.box.pack_start(l, False, False, 0)

    def _row(self, label, widget):
        h = Gtk.Box(spacing=12)
        h.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
        h.pack_start(widget, False, False, 0)
        self.box.pack_start(h, False, False, 0)

    def _switch(self, label, key):
        s = Gtk.Switch()
        s.set_active(bool(self.app.prefs[key]))
        s.connect("notify::active", lambda w, _p: self._set(key, w.get_active()))
        s.set_valign(Gtk.Align.CENTER)
        self._row(label, s)

    def _combo(self, label, key, options):
        c = Gtk.ComboBoxText()
        for k, v in options:
            c.append(k, v)
        c.set_active_id(str(self.app.prefs[key]))
        c.connect("changed", lambda w: self._set(key, w.get_active_id()))
        self._row(label, c)

    def _set(self, key, value):
        self.app.prefs[key] = value
        self.app.prefs_changed(key)

    def _clear(self, what):
        self.clear_status.set_text(self.app._("Limpando..."))
        engine.clear_data(self.app.context, what,
                          lambda: self.clear_status.set_text(self.app._("Dados apagados.")))


class BrowserApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pionix.Browser",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.s = config.load()
        self.tr = Translator(self.s.get("language"))
        self._ = self.tr.gettext
        self.prefs = store.Prefs()
        self.history = store.History(enabled=self.prefs["remember_history"])
        self.bookmarks = store.Bookmarks()
        self.downloads = []
        self.context = None
        self._private_ctx = None
        self.settings = None
        self.ucm = None
        self.dl_window = None
        self.lists = {}
        self.prefs_window = None

    # ----------------------------------------------------------------- setup
    def do_startup(self):
        Gtk.Application.do_startup(self)
        livetheme.follow(self._theme_changed)
        css = Gtk.CssProvider()
        css.load_from_data(CSS.encode())
        from gi.repository import Gdk  # noqa: PLC0415
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        try:  # memory/video tuning: optional, the browser works without it
            engine.prepare_environment(self.prefs)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self.settings = engine.make_settings(self.prefs)
        try:
            self.ucm = engine.user_content(self.prefs)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self.ucm = None
        self.context = self._setup_context(engine.make_context(self.prefs))
        accels = {
            "win.new-tab": ["<Control>t"], "win.close-tab": ["<Control>w", "<Control>F4"],
            "win.focus-address": ["<Control>l", "F6", "<Alt>d"], "win.reload": ["F5", "<Control>r"],
            "win.reload-bypass": ["<Control>F5", "<Shift>F5", "<Control><Shift>r"],
            "win.back": ["<Alt>Left", "BackSpace"], "win.forward": ["<Alt>Right"],
            "win.bookmark": ["<Control>d"], "win.find": ["<Control>f"], "win.fullscreen": ["F11"],
            "win.zoom-in": ["<Control>plus", "<Control>equal", "<Control>KP_Add"],
            "win.zoom-out": ["<Control>minus", "<Control>KP_Subtract"], "win.zoom-reset": ["<Control>0"],
            "win.next-tab": ["<Control>Tab", "<Control>Page_Down"],
            "win.prev-tab": ["<Control><Shift>Tab", "<Control>Page_Up"],
            "app.new-window": ["<Control>n"], "app.new-private": ["<Control><Shift>n", "<Control><Shift>p"],
            "app.history": ["<Control>h"], "app.downloads": ["<Control>j"],
            "app.bookmarks": ["<Control><Shift>o"],
        }
        for action, keys in accels.items():
            self.set_accels_for_action(action, keys)
        for name, fn in {"new-window": lambda: self.new_window(),
                         "new-private": lambda: self.new_window(private=True),
                         "history": lambda: self.show_list("history"),
                         "bookmarks": lambda: self.show_list("bookmarks"),
                         "downloads": self.show_downloads,
                         "preferences": self.show_prefs,
                         "about": self.show_about}.items():
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, f=fn: f())
            self.add_action(a)

    def _setup_context(self, ctx, private=False):
        ctx.register_uri_scheme("pionix", lambda req: self._pionix_scheme(req, private))
        ctx.connect("download-started", self._download_started)
        return ctx

    def private_context(self):
        if self._private_ctx is None:
            self._private_ctx = self._setup_context(engine.make_context(self.prefs, private=True), private=True)
        return self._private_ctx

    def settings_for(self, _private):
        return self.settings

    def _pionix_scheme(self, req, private):
        path = (req.get_path() or "").strip("/") or "inicio"
        if path != "inicio":
            req.finish_error(GLib.Error.new_literal(GLib.quark_from_string("pionix"), "not found", 404))
            return
        top = sorted(self.history.items[:400], key=lambda it: -it.get("visits", 1))[:8]
        html = pages.start_page(self._, config.palette(self.s),
                                store.SEARCH_ENGINES[self.prefs["search_engine"]],
                                self.bookmarks.items, top, private=private)
        data = html.encode("utf-8")
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data))
        req.finish(stream, len(data), "text/html")

    def _theme_changed(self, s):
        self.s = s

    # ----------------------------------------------------------------- windows
    def main_window(self):
        for w in self.get_windows():
            if isinstance(w, BrowserWindow) and not w.private:
                return w
        return None

    def new_window(self, uris=(), private=False, restore=False):
        w = BrowserWindow(self, private=private)
        opened = False
        if restore and not private and self.prefs["restore_session"]:
            opened = w.restore_session()
        for u in uris:
            w.new_tab(u, select=True)
            opened = True
        if not opened:
            w.new_tab(select=True)
        w.present()
        test_log("window", private=private, tabs=len(w.tabs))
        return w

    def open_in_window(self, uri):
        w = self.get_active_window()
        if not isinstance(w, BrowserWindow):
            w = self.main_window()
        if w is None:
            self.new_window([uri])
        else:
            w.new_tab(uri, select=True)
            w.present()

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        cwd = cmdline.get_cwd() or os.path.expanduser("~")
        private = "--private" in args or "--privada" in args
        uris = []
        for a in args:
            if a.startswith("--"):
                continue
            path = a if os.path.isabs(a) else os.path.join(cwd, a)
            if not a.lower().startswith(("http:", "https:", "file:", "about:", "pionix:")) and os.path.exists(path):
                uris.append(pages.file_uri(path))
            else:
                from .window import typed_to_uri  # noqa: PLC0415
                u = typed_to_uri(a, self.prefs)
                if u:
                    uris.append(u)
        existing = self.main_window()
        if existing is not None and not private and "--new-window" not in args:
            for u in uris:
                existing.new_tab(u, select=True)
            existing.present()
        else:
            self.new_window(uris, private=private, restore=existing is None and not uris)
        return 0

    def do_shutdown(self):
        for s in (self.prefs, self.history, self.bookmarks):
            s.flush_now()
        Gtk.Application.do_shutdown(self)

    # ----------------------------------------------------------------- prefs
    def prefs_changed(self, key):
        if key in ("javascript", "block_popups"):
            self.settings.set_enable_javascript(bool(self.prefs["javascript"]))
            self.settings.set_javascript_can_open_windows_automatically(not self.prefs["block_popups"])
        elif key in ("cookies", "tracking_prevention"):
            engine.apply_privacy(self.context, self.prefs)
            if self._private_ctx is not None:
                engine.apply_privacy(self._private_ctx, self.prefs, private=True)
        elif key == "remember_history":
            self.history.enabled = bool(self.prefs["remember_history"])
        elif key == "download_dir" and self.dl_window:
            self.dl_window.refresh()

    # ----------------------------------------------------------------- downloads
    def _download_started(self, _ctx, dl):
        d = Download(self, dl)
        self.downloads.append(d)
        test_log("download-started", uri=dl.get_request().get_uri())
        self.show_downloads()

    def downloads_changed(self, d):
        if self.dl_window is not None:
            self.dl_window.update(d)
        running = sum(1 for x in self.downloads if x.state == "running")
        for w in self.get_windows():
            if isinstance(w, BrowserWindow):
                w.b_downloads.set_tooltip_text(
                    self._("Downloads: {n} em andamento").format(n=running) if running else self._("Downloads (Ctrl+J)"))

    def restart_download(self, d):
        uri = d.dl.get_request().get_uri()
        self.downloads.remove(d)
        self.context.download_uri(uri)

    def clear_finished_downloads(self):
        self.downloads = [d for d in self.downloads if d.state == "running"]
        if self.dl_window:
            self.dl_window.refresh()

    def notify_download(self, d):
        n = Gio.Notification.new(self._("Download concluído"))
        n.set_body(d.name)
        self.send_notification(None, n)

    def show_downloads(self):
        if self.dl_window is None:
            self.dl_window = DownloadsWindow(self)
        else:
            self.dl_window.refresh()
        self.dl_window.set_transient_for(self.get_active_window())
        self.dl_window.show_all()
        self.dl_window.present()

    def show_list(self, kind):
        w = self.lists.get(kind)
        if w is None:
            w = self.lists[kind] = ListWindow(self, kind)
        else:
            w.refresh()
        w.show_all()
        w.present()

    def show_prefs(self):
        if self.prefs_window is None:
            self.prefs_window = PrefsWindow(self)
        self.prefs_window.show_all()
        self.prefs_window.present()

    def show_about(self):
        _ = self._
        d = Gtk.AboutDialog(transient_for=self.get_active_window(), modal=True)
        d.set_program_name(_("Pionix Browser"))
        d.set_logo_icon_name("pionix-browser")
        wk = f"{WebKit2.get_major_version()}.{WebKit2.get_minor_version()}.{WebKit2.get_micro_version()}"
        d.set_version(f"{engine.VERSION} · WebKitGTK {wk}")
        d.set_comments(_("Navegador do Pionix OS, feito sobre o motor de código aberto WebKitGTK.\n"
                         "Perfil de memória: {p}.").format(
            p=_("econômico (abas compartilham um processo)") if engine.low_memory_profile(self.prefs)
            else _("padrão (um processo por aba)"))
            + "\n" + _("Vídeo: até {w}×{h}, {f} quadros/s; decodificação por hardware: {hw}.").format(
                w=engine.video_limits(self.prefs)[0], h=engine.video_limits(self.prefs)[1],
                f=engine.video_limits(self.prefs)[2],
                hw=_("ativa") if engine.hw_decoding(self.prefs) else _("inativa"))
            + "\n" + (_("Isolamento das páginas (bubblewrap): ativo") if engine.sandbox_enabled(self.context)
                      else _("Isolamento das páginas (bubblewrap): desativado")))
        d.set_license_type(Gtk.License.MIT_X11)
        d.set_website("https://github.com/PietroJogos/PionixOS")
        d.run()
        d.destroy()


def main():
    # app_id on Wayland = prgname: match org.pionix.Browser.desktop
    GLib.set_prgname("org.pionix.Browser")
    GLib.set_application_name("Pionix Browser")
    return BrowserApp().run(sys.argv)
