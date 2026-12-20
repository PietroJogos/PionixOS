# SPDX-License-Identifier: MIT
"""Pionix Arquivos: a small file browser (navigate, open, create folder, rename, trash-free delete)."""

import os
import shutil
import stat
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from . import config, icons, livetheme, util  # noqa: E402
from .i18n import Translator  # noqa: E402

TEXT_EXT = {".txt", ".log", ".md", ".conf", ".cfg", ".ini", ".sh", ".py", ".json", ".xml", ".csv", ".c", ".h"}


class FilesWindow(Gtk.ApplicationWindow):
    def __init__(self, app, path):
        super().__init__(application=app)
        s = config.load()
        self._ = Translator(s.get("language")).gettext
        _ = self._
        livetheme.follow()
        self.fg = config.palette(s)["fg"]
        self.set_default_size(820, 540)
        self.set_icon_name("pionix-files")
        self.show_hidden = False
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        bar = Gtk.Box(spacing=4)
        for m in ("top", "bottom", "start", "end"):
            getattr(bar, f"set_margin_{m}")(6)
        for icon, tip, cb in (("go-back", _("Voltar"), self.back), ("go-up", _("Pasta acima"), self.up),
                              ("home", _("Pasta pessoal"), lambda: self.go(os.path.expanduser("~"))),
                              ("refresh", _("Atualizar"), lambda: self.go(self.path, push=False))):
            b = Gtk.Button()
            b.add(icons.ui_image(icon, 16, self.fg))
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, c=cb: c())
            bar.pack_start(b, False, False, 0)
        self.loc = Gtk.Entry()
        self.loc.connect("activate", lambda e: self.go(os.path.expanduser(e.get_text())))
        bar.pack_start(self.loc, True, True, 4)
        self.eject_b = Gtk.Button(label=_("Ejetar"))
        self.eject_b.set_tooltip_text(_("Desmontar a unidade USB com segurança antes de removê-la"))
        self.eject_b.connect("clicked", lambda *_: self.eject())
        self.eject_b.set_no_show_all(True)
        bar.pack_start(self.eject_b, False, False, 0)
        nb = Gtk.Button(label=_("Nova pasta"))
        nb.connect("clicked", lambda *_: self.new_folder())
        bar.pack_start(nb, False, False, 0)
        hb = Gtk.ToggleButton(label=_("Ocultos"))
        hb.connect("toggled", lambda w: (setattr(self, "show_hidden", w.get_active()), self.go(self.path, push=False)))
        bar.pack_start(hb, False, False, 0)
        box.pack_start(bar, False, False, 0)

        paned = Gtk.Paned()
        places = Gtk.ListBox()
        places.set_size_request(170, -1)
        for label, p in ((_("Pasta pessoal"), "~"), (_("Documentos"), "~/Documentos"),
                         (_("Downloads"), "~/Downloads"), (_("Partição de boot"), "/boot"),
                         (_("Logs"), "/var/log/pionix"), (_("Sistema (/)"), "/"), (_("Mídias USB"), "/media")):
            row = Gtk.ListBoxRow()
            row.path = os.path.expanduser(p)
            rb = Gtk.Box(spacing=8)
            for m in ("top", "bottom", "start", "end"):
                getattr(rb, f"set_margin_{m}")(6)
            rb.pack_start(icons.ui_image("folder" if p.startswith("~") else "storage", 16, self.fg), False, False, 0)
            rb.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            row.add(rb)
            places.add(row)
        places.connect("row-activated", lambda lb, r: self.go(r.path))
        paned.pack1(places, False, False)

        self.store = Gtk.ListStore(object, str, str, str, str)  # pixbuf, name, size, mtime, path
        self.view = Gtk.TreeView(model=self.store)
        col = Gtk.TreeViewColumn(_("Nome"))
        pr = Gtk.CellRendererPixbuf()
        col.pack_start(pr, False)
        col.set_cell_data_func(pr, lambda c, cell, m, it, d: cell.set_property("pixbuf", m[it][0]))
        tr = Gtk.CellRendererText()
        tr.set_property("ellipsize", Pango.EllipsizeMode.END)
        col.pack_start(tr, True)
        col.add_attribute(tr, "text", 1)
        col.set_expand(True)
        self.view.append_column(col)
        for i, t in ((2, _("Tamanho")), (3, _("Modificado"))):
            c = Gtk.TreeViewColumn(t, Gtk.CellRendererText(), text=i)
            self.view.append_column(c)
        self.view.connect("row-activated", self._activated)
        self.view.connect("button-press-event", self._press)
        sc = Gtk.ScrolledWindow()
        sc.add(self.view)
        paned.pack2(sc, True, False)
        box.pack_start(paned, True, True, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.set_margin_start(8)
        self.status.set_margin_bottom(4)
        box.pack_start(self.status, False, False, 0)
        self.history = []
        self.path = None
        self.go(path)
        self.show_all()

    
    def _media_root(path):
        return _media_root_of(path)

    def eject(self):
        _ = self._
        mp = self._media_root(self.path or "")
        if not mp:
            return
        self.go(os.path.expanduser("~"))
        rc, out, err = util.admin("eject", mp)
        if rc == 0:
            self.status.set_text(_("{d} pode ser removido com segurança.").format(d=os.path.basename(mp)))
        else:
            self.status.set_text(_("Não foi possível ejetar: feche os arquivos abertos nessa unidade."))

    def go(self, path, push=True):
        _ = self._
        path = os.path.abspath(path)
        try:
            entries = os.listdir(path)
        except OSError as exc:
            self.status.set_text(_("Não foi possível abrir: {e}").format(e=exc.strerror))
            return
        if push and self.path and self.path != path:
            self.history.append(self.path)
        self.path = path
        self.loc.set_text(path)
        self.eject_b.set_visible(self._media_root(path) is not None)
        self.set_title(f"{os.path.basename(path) or path} — {_('Arquivos')}")
        self.store.clear()
        folder = icons.ui_pixbuf("folder", 20, "#F59E0B")
        filepb = icons.ui_pixbuf("file", 20, self.fg)
        rows = []
        for n in entries:
            if n.startswith(".") and not self.show_hidden:
                continue
            p = os.path.join(path, n)
            try:
                st = os.stat(p)
            except OSError:
                continue
            isdir = stat.S_ISDIR(st.st_mode)
            rows.append((not isdir, n.lower(), folder if isdir else filepb, n,
                         "" if isdir else util.human_bytes(st.st_size),
                         time.strftime("%d/%m/%Y %H:%M", time.localtime(st.st_mtime)), p))
        rows.sort()
        for r in rows:
            self.store.append(list(r[2:]))
        self.status.set_text(_("{n} itens").format(n=len(rows)))

    def back(self):
        if self.history:
            self.go(self.history.pop(), push=False)

    def up(self):
        self.go(os.path.dirname(self.path))

    def _activated(self, view, tpath, col):
        p = self.store[tpath][4]
        if os.path.isdir(p):
            self.go(p)
        else:
            self.open_file(p)

    def open_file(self, p):
        ext = os.path.splitext(p)[1].lower()
        if ext in TEXT_EXT or ext == "" and os.path.getsize(p) < 2_000_000:
            util.spawn(["pionix-editor", p])
            return
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(p).get_uri(), None)
        except GLib.Error:
            self.status.set_text(self._("Nenhum aplicativo para abrir este tipo de arquivo."))

    def _selected(self):
        m, it = self.view.get_selection().get_selected()
        return m[it][4] if it else None

    def _press(self, view, ev):
        if ev.button != 3:
            return False
        res = view.get_path_at_pos(int(ev.x), int(ev.y))
        if res:
            view.get_selection().select_path(res[0])
        _ = self._
        menu = Gtk.Menu()
        sel = self._selected() if res else None
        items = [(_("Nova pasta"), self.new_folder), (_("Abrir terminal aqui"),
                                                       lambda: util.spawn(["foot", "--working-directory", self.path]))]
        if sel:
            items = [(_("Abrir"), lambda: self.open_file(sel) if os.path.isfile(sel) else self.go(sel)),
                     (_("Renomear…"), lambda: self.rename(sel)),
                     (_("Excluir…"), lambda: self.delete(sel))] + items
        for label, cb in items:
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _m, c=cb: c())
            menu.append(mi)
        menu.show_all()
        menu.popup_at_pointer(ev)
        return True

    def _ask(self, title, initial=""):
        d = Gtk.Dialog(title=title, transient_for=self, modal=True)
        d.add_button(self._("Cancelar"), Gtk.ResponseType.CANCEL)
        d.add_button(self._("OK"), Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        e = Gtk.Entry(text=initial, activates_default=True)
        d.get_content_area().pack_start(e, False, False, 8)
        d.show_all()
        r = d.run()
        v = e.get_text().strip()
        d.destroy()
        return v if r == Gtk.ResponseType.OK and v and "/" not in v else None

    def new_folder(self):
        n = self._ask(self._("Nome da nova pasta"), self._("Nova pasta"))
        if n:
            try:
                os.mkdir(os.path.join(self.path, n))
            except OSError as exc:
                self.status.set_text(exc.strerror)
            self.go(self.path, push=False)

    def rename(self, p):
        n = self._ask(self._("Novo nome"), os.path.basename(p))
        if n:
            try:
                os.rename(p, os.path.join(os.path.dirname(p), n))
            except OSError as exc:
                self.status.set_text(exc.strerror)
            self.go(self.path, push=False)

    def delete(self, p):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.OK_CANCEL,
                              text=self._("Excluir “{n}” permanentemente?").format(n=os.path.basename(p)))
        d.format_secondary_text(self._("Não há lixeira nesta versão; a exclusão não pode ser desfeita."))
        r = d.run()
        d.destroy()
        if r != Gtk.ResponseType.OK:
            return
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
        except OSError as exc:
            self.status.set_text(exc.strerror)
        self.go(self.path, push=False)


class FilesApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pionix.Files",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE | Gio.ApplicationFlags.NON_UNIQUE)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        path = args[0] if args else os.path.expanduser("~")
        FilesWindow(self, path).present()
        return 0


def main():
    # app_id on Wayland = prgname: match org.pionix.Files.desktop
    GLib.set_prgname("org.pionix.Files")
    return FilesApp().run(sys.argv)


def _media_mounts():
    out = []
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            for line in f:
                mp = line.split()[1].replace("\\040", " ")
                if mp.startswith("/media/") and mp.count("/") == 2:
                    out.append(mp)
    except OSError:
        pass
    return out


def _media_root_of(path):
    for mp in _media_mounts():
        if path == mp or path.startswith(mp + "/"):
            return mp
    return None
