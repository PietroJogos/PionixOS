# SPDX-License-Identifier: MIT
"""Dispositivos (mouse, keyboard, USB) and Áudio (output, volume, mute)."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .. import audio, config, icons, sysinfo, util  # noqa: E402
from . import widgets as W  # noqa: E402

USB_ICON = {"keyboard": "keyboard", "mouse": "mouse", "hid": "devices", "storage": "storage",
            "audio": "audio", "network": "ethernet", "bluetooth": "bluetooth", "hub": "usb", "other": "usb"}
USB_KIND = {"keyboard": "Teclado", "mouse": "Mouse", "hid": "Dispositivo de entrada",
            "storage": "Armazenamento", "audio": "Áudio", "network": "Rede",
            "bluetooth": "Bluetooth", "hub": "Hub USB", "other": "Dispositivo USB"}
SPEEDS = {"1.5": "USB 1.0 (1,5 Mb/s)", "12": "USB 1.1 (12 Mb/s)", "480": "USB 2.0 (480 Mb/s)",
          "5000": "USB 3.0 (5 Gb/s)"}


def keyboard_layout_combo(win, on_done=None):
    """Shared by Dispositivos and Idioma e região."""
    k = win.s["keyboard"]
    cur = next((i for i, l in enumerate(config.KEYBOARD_LAYOUTS)
                if l[0] == k.get("layout") and l[1] == (k.get("variant") or "")), 0)

    def changed(i):
        layout, variant, console, _label = config.KEYBOARD_LAYOUTS[i]
        win.s["keyboard"]["layout"] = layout
        win.s["keyboard"]["variant"] = variant
        win.save(compositor=True)
        util.admin("keymap", console)
        if on_done:
            on_done()
    return W.combo([(i, win._(l[3])) for i, l in enumerate(config.KEYBOARD_LAYOUTS)], cur, changed)


class DevicesPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Dispositivos"), _("Mouse, teclado e dispositivos USB conectados."))
        self.win = win
        m = win.s["mouse"]
        mg = self.group(_("Mouse"))
        mg.row(_("Velocidade do ponteiro"), None,
               W.hscale(-1.0, 1.0, 0.1, float(m.get("speed", 0.0)), lambda v: self._mouse("speed", round(v, 2)),
                        digits=1, marks=[0.0]))
        mg.row(_("Aceleração do ponteiro"), _("Desative para um movimento proporcional (jogos, desenho)."),
               W.switch(m.get("accel", "adaptive") == "adaptive",
                        lambda v: self._mouse("accel", "adaptive" if v else "flat")))
        mg.row(_("Rolagem natural"), _("O conteúdo acompanha o movimento da roda."),
               W.switch(m.get("natural_scroll", False), lambda v: self._mouse("natural_scroll", v)))
        mg.row(_("Modo canhoto"), _("Inverte os botões esquerdo e direito."),
               W.switch(m.get("left_handed", False), lambda v: self._mouse("left_handed", v)))
        mg.row(_("Tempo do clique duplo"), _("Em milissegundos."),
               W.hscale(200, 900, 50, int(m.get("double_click_ms", 400)),
                        lambda v: self._mouse("double_click_ms", int(v))))

        k = win.s["keyboard"]
        kg = self.group(_("Teclado"))
        kg.row(_("Layout do teclado"), _("Vale para a área de trabalho e para o console de texto."),
               keyboard_layout_combo(win))
        kg.row(_("Atraso da repetição"), _("Tempo segurando a tecla antes de repetir (ms)."),
               W.hscale(200, 1000, 50, int(k.get("repeat_delay", 600)), lambda v: self._kbd("repeat_delay", int(v))))
        kg.row(_("Velocidade da repetição"), _("Caracteres por segundo."),
               W.hscale(10, 60, 1, int(k.get("repeat_rate", 25)), lambda v: self._kbd("repeat_rate", int(v))))
        kg.row(_("Num Lock ligado ao iniciar"), None,
               W.switch(k.get("numlock", True), lambda v: self._kbd("numlock", v)))
        test = Gtk.Entry()
        test.set_placeholder_text(_("Digite aqui para testar o teclado (ç, á, ~, ´)…"))
        kg.widget(test)

        self.inputs = self.group(_("Dispositivos de entrada"))
        self.usb = self.group(_("Dispositivos USB"))
        self.refresh()
        self.every(4, self.refresh)

    def _mouse(self, key, value):
        self.win.s["mouse"][key] = value
        self.win.save(compositor=True)

    def _kbd(self, key, value):
        self.win.s["keyboard"][key] = value
        self.win.save(compositor=True)

    def refresh(self):
        _ = self.win._
        fg = config.palette(self.win.s)["fg"]
        devs = sysinfo.input_devices()
        sig = repr(devs) + repr([d["bus"] for d in sysinfo.usb_devices()])
        if getattr(self, "_sig", None) == sig:
            return
        self._sig = sig
        self.inputs.clear()
        if not devs:
            self.inputs.row(_("Nenhum teclado ou mouse detectado."))
        for d in devs:
            self.inputs.row(d["name"] or "?", _("Teclado") if d["kind"] == "keyboard" else _("Mouse / ponteiro"),
                            icon=icons.ui_image("keyboard" if d["kind"] == "keyboard" else "mouse", 20, fg))
        self.usb.clear()
        usb = [d for d in sysinfo.usb_devices()]
        if not usb:
            self.usb.row(_("Nenhum dispositivo USB encontrado."))
        for d in usb:
            kind = sysinfo.usb_kind(d)
            name = d["product"] or _(USB_KIND[kind])
            sub = f"{_(USB_KIND[kind])} · {d['manufacturer'] or '?'} · ID {d['vendor']}:{d['product_id']}"
            sp = SPEEDS.get(d["speed"])
            if sp:
                sub += f" · {sp}"
            self.usb.row(name, sub, icon=icons.ui_image(USB_ICON[kind], 20, fg))
        self.inputs.show_all()
        self.usb.show_all()


class AudioPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Áudio"), _("Saída de som: fone de ouvido (P2), HDMI ou dispositivo USB."))
        self.win = win
        self.out = self.group(_("Dispositivo de saída"))
        self.vol = self.group(_("Volume"))
        self._sig = None
        self.build()
        # plugging/unplugging a USB sound card or an HDMI monitor changes the list
        self.every(3, self._watch)

    def _watch(self):
        sig = [(o.name, o.available) for o in audio.outputs()]
        if sig != self._sig:
            self.build()

    def build(self):
        _ = self.win._
        self.out.clear()
        self.vol.clear()
        outs = audio.outputs()
        self._sig = [(o.name, o.available) for o in outs]
        if not outs:
            self.out.row(_("Nenhuma placa de som detectada."),
                         _("Verifique se dtparam=audio=on está em /boot/config.txt e se o monitor HDMI tem áudio."))
            self.out.show_all()
            return
        cur = audio.default_output(outs)
        first = None
        for o in outs:
            rb = Gtk.RadioButton.new_from_widget(first)
            first = first or rb
            rb.set_active(o is cur)
            rb.connect("toggled", lambda w, n=o.name: w.get_active() and self._select(n))
            sub = o.detail
            if not o.available:
                sub = _("Nada conectado") + (f" · {sub}" if sub else "")
            self.out.row(_(o.label), sub, rb)
        if cur.volume is None:
            self.vol.row(_("Este dispositivo não tem controle de volume por software."),
                         _("Ajuste o volume no próprio monitor ou TV."))
        else:
            self.vol.row(_("Volume"), _(cur.label),
                         W.hscale(0, 100, 1, min(cur.volume, 100), lambda v: audio.set_volume(v, cur.name)))
            self.vol.row(_("Mudo"), None, W.switch(bool(cur.muted), lambda v: audio.set_muted(v, cur.name)))
        self.vol.widget(W.button(_("Testar som"), lambda: audio.test_sound(cur.name)))
        if cur.backend == "alsa":
            self.vol.row(_("Servidor de som parado"),
                         _("Usando o ALSA diretamente: só um programa toca som por vez."))
        self.out.show_all()
        self.vol.show_all()

    def _select(self, name):
        audio.set_default(name)
        self.build()
