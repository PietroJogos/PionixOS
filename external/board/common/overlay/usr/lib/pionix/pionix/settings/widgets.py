# SPDX-License-Identifier: MIT
"""Building blocks for Pionix Settings pages."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

CSS = """
.px-sidebar { background-color: alpha(@theme_fg_color, 0.035); border-right: 1px solid alpha(@theme_fg_color, 0.10); }
.px-sidebar list, .px-sidebar list row { background-color: transparent; }
.px-sidebar list row { padding: 8px 12px; border-radius: 8px; margin: 1px 8px; }
.px-sidebar list row:selected { background-color: @accent_color; color: #ffffff; }
.px-page-title { font-size: 18pt; font-weight: bold; }
.px-page-sub { opacity: 0.7; }
.px-group-title { font-weight: bold; font-size: 10.5pt; margin-top: 14px; }
.px-group { border: 1px solid alpha(@theme_fg_color, 0.12); border-radius: 12px;
  background-color: alpha(@theme_fg_color, 0.025); }
.px-row { padding: 10px 14px; border-bottom: 1px solid alpha(@theme_fg_color, 0.07); }
.px-row:last-child { border-bottom: none; }
.px-row-sub, .px-dim { opacity: 0.68; font-size: 9pt; }
.px-hero { border-radius: 14px; padding: 18px; background-image: linear-gradient(120deg, #0E7C74, #2E2A78); color: #ffffff; }
.px-hero label { color: #ffffff; }
.px-hero .px-hero-title { font-size: 20pt; font-weight: bold; }
.px-swatch { border-radius: 16px; min-width: 32px; min-height: 32px; padding: 0; border: 2px solid transparent; }
.px-swatch.px-current { border-color: @theme_fg_color; }
.px-thumb { border-radius: 10px; padding: 4px; border: 2px solid transparent; background: none; }
.px-thumb.px-current { border-color: @accent_color; }
.px-ok { color: #16A34A; } .px-warn { color: #D97706; } .px-bad { color: #DC2626; }
"""


class Page(Gtk.ScrolledWindow):
    def __init__(self, title, subtitle=""):
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in ("top", "bottom", "start", "end"):
            getattr(self.box, f"set_margin_{m}")(24 if m in ("start", "end") else 20)
        clamp = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.box.set_size_request(640, -1)
        clamp.set_center_widget(self.box)
        self.add(clamp)
        t = Gtk.Label(label=title, xalign=0)
        t.get_style_context().add_class("px-page-title")
        self.box.pack_start(t, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle, xalign=0)
            s.set_line_wrap(True)
            s.get_style_context().add_class("px-page-sub")
            self.box.pack_start(s, False, False, 0)
        self.timers = []

    def append(self, widget, expand=False):
        self.box.pack_start(widget, expand, expand, 0)
        return widget

    def group(self, title=None, subtitle=None):
        g = Group(title, subtitle)
        self.box.pack_start(g, False, False, 0)
        return g

    def every(self, seconds, fn):
        """Periodic refresh while the page is mapped."""
        def tick():
            if self.get_mapped():
                fn()
            return True
        self.timers.append(GLib.timeout_add_seconds(seconds, tick))

    def on_show(self):
        pass


class Group(Gtk.Box):
    def __init__(self, title=None, subtitle=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        if title:
            t = Gtk.Label(label=title, xalign=0)
            t.get_style_context().add_class("px-group-title")
            self.pack_start(t, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle, xalign=0)
            s.set_line_wrap(True)
            s.get_style_context().add_class("px-dim")
            self.pack_start(s, False, False, 0)
        self.frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.frame.get_style_context().add_class("px-group")
        self.pack_start(self.frame, False, False, 0)

    def row(self, title, subtitle=None, widget=None, icon=None):
        r = Gtk.Box(spacing=12)
        r.get_style_context().add_class("px-row")
        if icon is not None:
            r.pack_start(icon, False, False, 0)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tb.set_valign(Gtk.Align.CENTER)
        tl = Gtk.Label(label=title, xalign=0)
        tl.set_line_wrap(True)
        tb.pack_start(tl, False, False, 0)
        sl = None
        if subtitle is not None:
            sl = Gtk.Label(label=subtitle, xalign=0)
            sl.set_line_wrap(True)
            sl.set_selectable(True)
            sl.get_style_context().add_class("px-row-sub")
            tb.pack_start(sl, False, False, 0)
        r.pack_start(tb, True, True, 0)
        if widget is not None:
            widget.set_valign(Gtk.Align.CENTER)
            r.pack_end(widget, False, False, 0)
        self.frame.pack_start(r, False, False, 0)
        r.title_label, r.sub_label = tl, sl
        return r

    def info(self, title, value=""):
        """Read-only key/value row; returns the value label."""
        v = Gtk.Label(label=value, xalign=1)
        v.set_selectable(True)
        v.set_line_wrap(True)
        v.set_max_width_chars(42)
        v.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.row(title, None, v)
        return v

    def widget(self, w):
        r = Gtk.Box()
        r.get_style_context().add_class("px-row")
        r.pack_start(w, True, True, 0)
        self.frame.pack_start(r, False, False, 0)
        return w

    def clear(self):
        for c in self.frame.get_children():
            c.destroy()


def switch(active, on_change):
    sw = Gtk.Switch()
    sw.set_active(bool(active))
    sw.connect("notify::active", lambda w, _p: on_change(w.get_active()))
    return sw


def combo(options, current, on_change):
    """options: [(value, label)]"""
    c = Gtk.ComboBoxText()
    for i, (val, label) in enumerate(options):
        c.append(str(i), label)
        if val == current:
            c.set_active(i)
    if c.get_active() < 0 and options:
        c.set_active(0)
    c.connect("changed", lambda w: on_change(options[int(w.get_active_id())][0])
              if w.get_active_id() is not None else None)
    return c


def hscale(lo, hi, step, value, on_change, width=240, digits=0, marks=None):
    s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
    s.set_value(value)
    s.set_digits(digits)
    s.set_size_request(width, -1)
    s.set_draw_value(True)
    s.set_value_pos(Gtk.PositionType.RIGHT)
    for m in marks or []:
        s.add_mark(m, Gtk.PositionType.BOTTOM, None)
    pending = {"t": None}

    def changed(w):
        if pending["t"]:
            GLib.source_remove(pending["t"])

        def fire():
            pending["t"] = None
            on_change(w.get_value())
            return False
        pending["t"] = GLib.timeout_add(250, fire)
    s.connect("value-changed", changed)
    return s


def button(label, on_click, suggested=False, destructive=False):
    b = Gtk.Button(label=label)
    if suggested:
        b.get_style_context().add_class("suggested-action")
    if destructive:
        b.get_style_context().add_class("destructive-action")
    b.connect("clicked", lambda *_: on_click())
    return b


def confirm(parent, title, text, ok_label, destructive=False):
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text=title)
    d.format_secondary_text(text)
    d.add_button(parent._("Cancelar"), Gtk.ResponseType.CANCEL)
    ok = d.add_button(ok_label, Gtk.ResponseType.OK)
    ok.get_style_context().add_class("destructive-action" if destructive else "suggested-action")
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def message(parent, title, text, error=False):
    d = Gtk.MessageDialog(transient_for=parent, modal=True,
                          message_type=Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO,
                          buttons=Gtk.ButtonsType.OK, text=title)
    if text:
        d.format_secondary_text(text)
    d.run()
    d.destroy()


def ask_text(parent, title, text, secret=False):
    d = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    d.add_button(parent._("Cancelar"), Gtk.ResponseType.CANCEL)
    ok = d.add_button(parent._("Conectar"), Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    box = d.get_content_area()
    box.set_spacing(8)
    for m in ("top", "bottom", "start", "end"):
        getattr(box, f"set_margin_{m}")(14)
    box.pack_start(Gtk.Label(label=text, xalign=0), False, False, 0)
    e = Gtk.Entry()
    e.set_visibility(not secret)
    e.set_activates_default(True)
    box.pack_start(e, False, False, 0)
    if secret:
        show = Gtk.CheckButton(label=parent._("Mostrar senha"))
        show.connect("toggled", lambda w: e.set_visibility(w.get_active()))
        box.pack_start(show, False, False, 0)
    d.show_all()
    r = d.run()
    val = e.get_text()
    d.destroy()
    return val if r == Gtk.ResponseType.OK else None


def status_label(text="", kind=None):
    l = Gtk.Label(label=text, xalign=0)
    l.set_line_wrap(True)
    if kind:
        l.get_style_context().add_class(f"px-{kind}")
    return l


def new_password(parent, title, text, minimum=8):
    """Ask for a new password twice. Returns it, or None if cancelled."""
    _ = parent._
    d = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    d.add_button(_("Cancelar"), Gtk.ResponseType.CANCEL)
    ok = d.add_button(_("Salvar senha"), Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")
    ok.set_sensitive(False)
    d.set_default_response(Gtk.ResponseType.OK)
    box = d.get_content_area()
    box.set_spacing(8)
    for m in ("top", "bottom", "start", "end"):
        getattr(box, f"set_margin_{m}")(14)
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.set_line_wrap(True)
    lbl.set_max_width_chars(48)
    box.pack_start(lbl, False, False, 0)
    e1, e2 = Gtk.Entry(), Gtk.Entry()
    for e, ph in ((e1, _("Nova senha")), (e2, _("Repita a senha"))):
        e.set_visibility(False)
        e.set_placeholder_text(ph)
        e.set_activates_default(True)
        box.pack_start(e, False, False, 0)
    hint = status_label("")
    box.pack_start(hint, False, False, 0)

    def check(*_a):
        a, b = e1.get_text(), e2.get_text()
        if len(a) < minimum:
            hint.set_text(_("Use pelo menos {n} caracteres.").format(n=minimum))
            ok.set_sensitive(False)
        elif a != b:
            hint.set_text(_("As senhas não são iguais."))
            ok.set_sensitive(False)
        else:
            hint.set_text("")
            ok.set_sensitive(True)
    e1.connect("changed", check)
    e2.connect("changed", check)
    check()
    d.show_all()
    while True:
        r = d.run()
        if r != Gtk.ResponseType.OK or ok.get_sensitive():
            break
    val = e1.get_text()
    d.destroy()
    return val if r == Gtk.ResponseType.OK else None
