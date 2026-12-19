# SPDX-License-Identifier: MIT
"""Pionix Editor de texto: open, edit and save plain text files."""

import os
import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import config, livetheme  # noqa: E402
from .i18n import Translator  # noqa: E402


class EditorWindow(Gtk.ApplicationWindow):
    def __init__(self, app, path=None, readonly=False):
        super().__init__(application=app)
        s = config.load()
        self._ = Translator(s.get("language")).gettext
        _ = self._
        livetheme.follow()
        self.set_default_size(760, 560)
        self.set_icon_name("pionix-editor")
        self.path = None
        self.readonly = readonly
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        bar = Gtk.Box(spacing=4)
        for m in ("top", "bottom", "start", "end"):
            getattr(bar, f"set_margin_{m}")(6)
        for label, cb in ((_("Novo"), self.new), (_("Abrir…"), self.open_dialog),
                          (_("Salvar"), self.save), (_("Salvar como…"), self.save_as)):
            b = Gtk.Button(label=label)
            b.set_focus_on_click(False)
            b.connect("clicked", lambda _b, c=cb: c())
            b.set_sensitive(not (readonly and label != _("Abrir…") and label != _("Novo")))
            bar.pack_start(b, False, False, 0)
        self.wrap = Gtk.CheckButton(label=_("Quebrar linhas"))
        self.wrap.set_active(True)
        self.wrap.connect("toggled", lambda w: self.view.set_wrap_mode(
            Gtk.WrapMode.WORD_CHAR if w.get_active() else Gtk.WrapMode.NONE))
        bar.pack_end(self.wrap, False, False, 0)
        box.pack_start(bar, False, False, 0)
        self.view = Gtk.TextView()
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.set_left_margin(10)
        self.view.set_top_margin(8)
        self.view.set_editable(not readonly)
        self.buf = self.view.get_buffer()
        self.buf.connect("modified-changed", lambda *_: self._title())
        sc = Gtk.ScrolledWindow()
        sc.add(self.view)
        box.pack_start(sc, True, True, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.set_margin_start(8)
        self.status.set_margin_bottom(4)
        box.pack_start(self.status, False, False, 0)
        self.buf.connect("mark-set", lambda *_: self._pos())
        acc = Gtk.AccelGroup()
        self.add_accel_group(acc)
        for key, cb in (("s", self.save), ("o", self.open_dialog), ("n", self.new)):
            acc.connect(Gdk.keyval_from_name(key), Gdk.ModifierType.CONTROL_MASK, 0,
                        lambda *a, c=cb: c() or True)
        self.connect("delete-event", self._closing)
        if path:
            self.load(path)
        self._title()
        self.show_all()
        # typing goes to the text, never to a toolbar button
        self.view.grab_focus()

    def _title(self):
        name = os.path.basename(self.path) if self.path else self._("Sem título")
        mark = "• " if self.buf.get_modified() else ""
        self.set_title(f"{mark}{name} — {self._('Editor de texto')}")

    def _pos(self):
        it = self.buf.get_iter_at_mark(self.buf.get_insert())
        self.status.set_text(self._("Linha {l}, coluna {c}").format(l=it.get_line() + 1, c=it.get_line_offset() + 1)
                             + (f" · {self.path}" if self.path else ""))

    def load(self, path):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            self.status.set_text(exc.strerror)
            return
        self.path = os.path.abspath(path)
        self.buf.set_text(text)
        self.buf.place_cursor(self.buf.get_start_iter())
        self.buf.set_modified(False)
        self._title()
        self._pos()

    def new(self):
        if self._confirm_discard():
            self.path = None
            self.buf.set_text("")
            self.buf.set_modified(False)
            self._title()
            self._pos()
            self.view.grab_focus()

    def _chooser(self, action):
        d = Gtk.FileChooserDialog(title=self._("Abrir arquivo") if action == Gtk.FileChooserAction.OPEN
                                  else self._("Salvar arquivo"), transient_for=self, action=action)
        d.add_button(self._("Cancelar"), Gtk.ResponseType.CANCEL)
        d.add_button(self._("Abrir") if action == Gtk.FileChooserAction.OPEN else self._("Salvar"),
                     Gtk.ResponseType.OK)
        d.set_do_overwrite_confirmation(True)
        d.set_current_folder(os.path.dirname(self.path) if self.path else os.path.expanduser("~"))
        r = d.run()
        f = d.get_filename()
        d.destroy()
        return f if r == Gtk.ResponseType.OK else None

    def open_dialog(self):
        if self._confirm_discard():
            f = self._chooser(Gtk.FileChooserAction.OPEN)
            if f:
                self.load(f)

    def save(self):
        if self.readonly:
            return
        if not self.path:
            return self.save_as()
        text = self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), True)
        try:
            tmp = self.path + ".pionix-tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp, self.path)
        except OSError as exc:
            self.status.set_text(self._("Erro ao salvar: {e}").format(e=exc.strerror))
            return
        self.buf.set_modified(False)
        self.status.set_text(self._("Salvo em {p}").format(p=self.path))

    def save_as(self):
        f = self._chooser(Gtk.FileChooserAction.SAVE)
        if f:
            self.path = f
            self.save()
            self._title()

    def _confirm_discard(self):
        if not self.buf.get_modified():
            return True
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.NONE, text=self._("Descartar as alterações não salvas?"))
        d.add_button(self._("Cancelar"), Gtk.ResponseType.CANCEL)
        d.add_button(self._("Descartar"), Gtk.ResponseType.OK)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.OK

    def _closing(self, *args):
        return not self._confirm_discard()


class EditorApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pionix.Editor",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE | Gio.ApplicationFlags.NON_UNIQUE)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        ro = "--readonly" in args
        files = [a for a in args if not a.startswith("--")]
        EditorWindow(self, files[0] if files else None, ro).present()
        return 0


def main():
    # app_id on Wayland = prgname: match org.pionix.Editor.desktop
    GLib.set_prgname("org.pionix.Editor")
    Pango  # noqa: B018 - keep import (font fallback in some builds)
    return EditorApp().run(sys.argv)
