# SPDX-License-Identifier: MIT
"""Personalização: theme, accent colour, wallpaper, desktop icons, taskbar."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .. import config, perf, svg  # noqa: E402
from . import widgets as W  # noqa: E402

ACCENT_NAMES = {"teal": "Píon (verde-água)", "violet": "Quark (violeta)", "blue": "Azul",
                "green": "Verde", "amber": "Âmbar", "coral": "Coral", "pink": "Rosa"}
WALL_NAMES = {"orbita": "Órbita", "aurora": "Aurora", "horizonte": "Horizonte", "grafite": "Grafite"}


class PersonalPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Personalização"), _("As mudanças são aplicadas imediatamente."))
        self.win = win
        s = win.s

        g = self.group(_("Tema"))
        tb = Gtk.Box(spacing=8)
        dark = Gtk.RadioButton.new_with_label(None, _("Escuro"))
        light = Gtk.RadioButton.new_with_label_from_widget(dark, _("Claro"))
        (dark if s["theme"] == "dark" else light).set_active(True)
        dark.connect("toggled", lambda w: w.get_active() and self._set("theme", "dark", compositor=True, gtk=True))
        light.connect("toggled", lambda w: w.get_active() and self._set("theme", "light", compositor=True, gtk=True))
        tb.pack_start(dark, False, False, 0)
        tb.pack_start(light, False, False, 12)
        g.row(_("Modo de cores"), _("Aplica-se à área de trabalho, às janelas e aos aplicativos GTK."), tb)

        sw = Gtk.Box(spacing=8)
        self.swatches = {}
        for name, hexc in config.ACCENTS.items():
            b = Gtk.Button()
            b.get_style_context().add_class("px-swatch")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background-image: none; background-color: {hexc}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            b.set_tooltip_text(_(ACCENT_NAMES.get(name, name)))
            b.connect("clicked", lambda _b, n=name: self._accent(n))
            sw.pack_start(b, False, False, 0)
            self.swatches[name] = b
        self._mark_accent()
        g.row(_("Cor de destaque"), _("Botões, seleções, barra de tarefas e bordas das janelas."), sw)

        wg = self.group(_("Papel de parede"))
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(8)
        flow.set_row_spacing(8)
        self.thumbs = {}
        for name in config.WALLPAPERS:
            b = Gtk.Button()
            b.get_style_context().add_class("px-thumb")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            img = Gtk.Image()
            pb = svg.load_any(config.wallpaper_path(name), 144, 81)
            if pb is not None:
                img.set_from_pixbuf(pb)
            else:
                img.set_size_request(144, 81)
            box.pack_start(img, False, False, 0)
            box.pack_start(Gtk.Label(label=WALL_NAMES.get(name, name)), False, False, 0)
            b.add(box)
            b.connect("clicked", lambda _b, n=name: self._wall(n))
            flow.add(b)
            self.thumbs[name] = b
        cb = Gtk.Button()
        cb.get_style_context().add_class("px-thumb")
        cbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        # a CSS-coloured box (no cairo draw handlers without pycairo)
        self.color_area = Gtk.Box()
        self.color_area.set_name("px-color-swatch")
        self.color_area.set_size_request(144, 81)
        self.color_css = Gtk.CssProvider()
        self.color_area.get_style_context().add_provider(
            self.color_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10)
        self._paint_color()
        cbox.pack_start(self.color_area, False, False, 0)
        cbox.pack_start(Gtk.Label(label=_("Cor sólida")), False, False, 0)
        cb.add(cbox)
        cb.connect("clicked", lambda *_: self._wall("color"))
        flow.add(cb)
        self.thumbs["color"] = cb
        wg.widget(flow)
        rgba = Gdk.RGBA()
        rgba.parse(s.get("wallpaper_color", "#1F2933"))
        self.color_btn = Gtk.ColorButton.new_with_rgba(rgba)
        self.color_btn.connect("color-set", self._color_set)
        wg.row(_("Cor do fundo"), _("Usada pela opção “Cor sólida”."), self.color_btn)
        self._mark_wall()

        dg = self.group(_("Área de trabalho"))
        dg.row(_("Mostrar ícones na área de trabalho"), None,
               W.switch(s.get("desktop_icons", True), lambda v: self._set("desktop_icons", v)))

        pg = self.group(_("Barra de tarefas"))
        pg.row(_("Posição"), None, W.combo([("bottom", _("Embaixo")), ("top", _("Em cima"))],
                                           s["panel_position"], lambda v: self._set("panel_position", v)))
        pg.row(_("Tamanho"), None, W.combo([("small", _("Pequena")), ("normal", _("Normal")),
                                            ("large", _("Grande"))],
                                           s["panel_size"], lambda v: self._set("panel_size", v)))
        pg.row(_("Mostrar títulos das janelas"), None,
               W.switch(s.get("panel_labels", True), lambda v: self._set("panel_labels", v)))
        pg.row(_("Relógio de 24 horas"), None,
               W.switch(s.get("clock_24h", True), lambda v: self._set("clock_24h", v)))
        pg.row(_("Mostrar segundos"), None,
               W.switch(s.get("clock_seconds", False), lambda v: self._set("clock_seconds", v)))
        pg.row(_("Mostrar a data"), None,
               W.switch(s.get("clock_date", True), lambda v: self._set("clock_date", v)))

        # ---- visual effects (0.0.4): animations, shadows, transparency
        fx = perf.effects(s)
        e = s.setdefault("effects", dict(config.DEFAULTS["effects"]))
        eg = self.group(_("Efeitos visuais"),
                        _("Automático: modo {m} ({r}).").format(
                            m=_("leve") if fx["light"] else _("completo"), r=_(fx["reason_tmpl"]).format(**fx["reason_args"])))
        eg.row(_("Desempenho"), _("O modo leve economiza memória e processador (Raspberry Pi 3 B+)."),
               W.combo([("auto", _("Automático")), ("light", _("Modo leve")), ("full", _("Modo completo"))],
                       e.get("profile", "auto"), lambda v: self._fx("profile", v)))
        eg.row(_("Animações"), _("Abrir, fechar, minimizar e maximizar janelas; menus e barra de tarefas."),
               W.combo([("auto", _("Automático")), ("full", _("Completas")), ("lite", _("Leves (só esmaecer)")),
                        ("off", _("Desligadas"))], e.get("animations", "auto"),
                       lambda v: self._fx("animations", v)))
        eg.row(_("Sombras nas janelas"), None,
               W.combo([("auto", _("Automático")), ("on", _("Ligadas")), ("off", _("Desligadas"))],
                       e.get("shadows", "auto"), lambda v: self._fx("shadows", v)))
        eg.row(_("Transparência da barra e dos menus"), None,
               W.combo([("auto", _("Automático")), ("on", _("Ligada")), ("off", _("Desligada"))],
                       e.get("transparency", "auto"), lambda v: self._fx("transparency", v)))

    def _fx(self, key, value):
        self.win.s.setdefault("effects", dict(config.DEFAULTS["effects"]))[key] = value
        self.win.save(compositor=True, gtk=True)

    def _set(self, key, value, compositor=False, gtk=False):
        self.win.s[key] = value
        self.win.save(compositor=compositor, gtk=gtk)

    def _accent(self, name):
        self.win.s["accent"] = name
        self.win.save(compositor=True, gtk=True)
        self._mark_accent()

    def _mark_accent(self):
        for n, b in self.swatches.items():
            ctx = b.get_style_context()
            (ctx.add_class if n == self.win.s["accent"] else ctx.remove_class)("px-current")

    def _wall(self, name):
        self._set("wallpaper", name)
        self._mark_wall()

    def _mark_wall(self):
        for n, b in self.thumbs.items():
            ctx = b.get_style_context()
            (ctx.add_class if n == self.win.s.get("wallpaper") else ctx.remove_class)("px-current")

    def _paint_color(self):
        rgba = Gdk.RGBA()
        if not rgba.parse(self.win.s.get("wallpaper_color", "#1F2933")):
            rgba.parse("#1F2933")
        css = "#px-color-swatch {{ background-color: {}; border-radius: 6px; }}".format(rgba.to_string())
        self.color_css.load_from_data(css.encode())

    def _color_set(self, btn):
        c = btn.get_rgba()
        self.win.s["wallpaper_color"] = "#{:02X}{:02X}{:02X}".format(
            int(c.red * 255), int(c.green * 255), int(c.blue * 255))
        self._paint_color()
        self._wall("color")
