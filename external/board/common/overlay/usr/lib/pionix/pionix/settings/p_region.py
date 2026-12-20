# SPDX-License-Identifier: MIT
"""Idioma e região (language, keyboard, date/time, timezone) and Energia."""

import os
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import sysinfo, util  # noqa: E402
from . import widgets as W  # noqa: E402
from .p_devices import keyboard_layout_combo  # noqa: E402

ZONEINFO = "/usr/share/zoneinfo"
REGIONS = ["America", "Europe", "Africa", "Asia", "Atlantic", "Australia", "Pacific", "Indian", "Antarctica"]
GOVERNORS = {
    "ondemand": "Equilibrado (ondemand)",
    "schedutil": "Automático (schedutil)",
    "performance": "Desempenho máximo",
    "powersave": "Economia de energia",
    "conservative": "Conservador",
    "userspace": "Manual (userspace)",
}


def zones():
    out = {}
    for region in REGIONS:
        base = os.path.join(ZONEINFO, region)
        if not os.path.isdir(base):
            continue
        cities = []
        for root, _dirs, files in os.walk(base):
            for f in files:
                rel = os.path.relpath(os.path.join(root, f), base)
                cities.append(rel)
        out[region] = sorted(cities)
    return out


def current_zone():
    z = util.read_first("/etc/timezone")
    if z:
        return z
    try:
        link = os.readlink("/etc/localtime")
        if "zoneinfo/" in link:
            return link.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return "America/Sao_Paulo"


class RegionPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Idioma e região"))
        self.win = win
        lg = self.group(_("Idioma"), _("A área de trabalho muda na hora; aplicativos já abertos mudam ao serem reabertos."))
        lg.row(_("Idioma do sistema"), None,
               W.combo([("pt_BR", "Português (Brasil)"), ("en", "English (US)")],
                       win.s.get("language", "pt_BR"), self._lang))
        kg = self.group(_("Teclado"))
        kg.row(_("Layout do teclado"), _("ABNT2 é o padrão brasileiro (tem a tecla Ç)."), keyboard_layout_combo(win))

        dg = self.group(_("Data e hora"))
        self.now = dg.info(_("Agora"), "")
        dg.row(_("Formato de 24 horas"), None,
               W.switch(win.s.get("clock_24h", True), lambda v: self._set("clock_24h", v)))
        ntp_on = util.read_first("/etc/pionix/ntp") != "off"
        dg.row(_("Ajustar automaticamente pela internet (NTP)"),
               _("O Raspberry Pi não tem relógio com bateria: sem internet, a hora é restaurada do último desligamento."),
               W.switch(ntp_on, self._ntp))
        self.zones = zones()
        cz = current_zone()
        region, _sep, city = cz.partition("/")
        self.cur_region = region
        self.region_combo = W.combo([(r, _(r)) for r in self.zones], region, self._region)
        self.city_combo = Gtk.ComboBoxText.new_with_entry()
        self.city_combo.set_size_request(220, -1)
        self._fill_cities(region, city)
        self.city_combo.connect("changed", self._city)
        tz = Gtk.Box(spacing=6)
        tz.pack_start(self.region_combo, False, False, 0)
        tz.pack_start(self.city_combo, False, False, 0)
        dg.row(_("Fuso horário"), cz, tz)
        self.tz_row_sub = dg.frame.get_children()[-1].sub_label
        man = Gtk.Box(spacing=6)
        lt = time.localtime()
        self.date_e = Gtk.Entry(text=time.strftime("%Y-%m-%d", lt), width_chars=11)
        self.time_e = Gtk.Entry(text=time.strftime("%H:%M", lt), width_chars=6)
        man.pack_start(self.date_e, False, False, 0)
        man.pack_start(self.time_e, False, False, 0)
        man.pack_start(W.button(_("Definir"), self._set_time), False, False, 0)
        dg.row(_("Ajuste manual"), _("Formato AAAA-MM-DD e HH:MM."), man)
        self.msg = W.status_label("")
        dg.widget(self.msg)
        self._tick()
        self.every(1, self._tick)

    def _set(self, k, v):
        self.win.s[k] = v
        self.win.save()

    def _lang(self, v):
        self.win.s["language"] = v
        self.win.save(compositor=True)
        W.message(self.win, self.win._("Idioma alterado"),
                  self.win._("Reabra as Configurações para ver o novo idioma."))

    def _tick(self):
        self.now.set_text(self.win.i18n.long_date(time.localtime()) + "  " + time.strftime("%H:%M:%S"))

    def _ntp(self, on):
        rc, out, err = util.admin("ntp", "on" if on else "off")
        self.msg.set_text("" if rc == 0 else self.win._("Falha: {msg}").format(msg=(err or out).strip()))

    def _fill_cities(self, region, city=None):
        self.city_combo.remove_all()
        for i, c in enumerate(self.zones.get(region, [])):
            self.city_combo.append(c, c.replace("_", " "))
        if city:
            self.city_combo.set_active_id(city)

    def _region(self, r):
        self.cur_region = r
        self._fill_cities(r)

    def _city(self, combo):
        city = combo.get_active_id()
        if not city:
            return
        zone = f"{self.cur_region}/{city}"
        rc, out, err = util.admin("timezone", zone)
        if rc == 0:
            os.environ["TZ"] = zone
            time.tzset()
            self.msg.set_text(self.win._("Fuso horário: {z}").format(z=zone))
            if self.tz_row_sub:
                self.tz_row_sub.set_text(zone)
        else:
            self.msg.set_text(self.win._("Falha: {msg}").format(msg=(err or out).strip()))

    def _set_time(self):
        value = f"{self.date_e.get_text().strip()} {self.time_e.get_text().strip()}:00"
        rc, out, err = util.admin("set-time", value)
        self.msg.set_text(self.win._("Data e hora definidas.") if rc == 0
                          else self.win._("Falha: {msg}").format(msg=(err or out).strip()))


class PowerPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Energia"), _("O Raspberry Pi não tem bateria, suspensão nem hibernação; "
                                         "estas são as opções de energia disponíveis no hardware."))
        self.win = win
        ag = self.group(_("Desligar ou reiniciar"))
        box = Gtk.Box(spacing=8)
        box.pack_start(W.button(_("Desligar"), lambda: self._power("poweroff"), destructive=True), False, False, 0)
        box.pack_start(W.button(_("Reiniciar"), lambda: self._power("reboot")), False, False, 0)
        ag.widget(box)
        ag.row(_("Depois que a tela apagar e o LED verde parar de piscar, a energia pode ser retirada com segurança."))

        cpu = sysinfo.cpu_info()
        cg = self.group(_("Desempenho do processador"))
        self.freq = cg.info(_("Frequência atual"))
        if cpu["governors"]:
            cg.row(_("Perfil de energia da CPU"), _("“Economia de energia” reduz o aquecimento; "
                                                    "“Desempenho máximo” deixa a CPU sempre na frequência máxima."),
                   W.combo([(g, _(GOVERNORS.get(g, g))) for g in cpu["governors"]], cpu["governor"], self._gov))
        else:
            cg.row(_("Controle de frequência (cpufreq) não disponível neste kernel."))
        self.pmsg = W.status_label("")
        cg.widget(self.pmsg)

        sg = self.group(_("Tela"))
        sg.row(_("Desligar a tela após inatividade"), None,
               W.combo([(0, _("Nunca")), (2, _("2 minutos")), (5, _("5 minutos")), (10, _("10 minutos")),
                        (15, _("15 minutos")), (30, _("30 minutos"))],
                       int(win.s["power"].get("blank_minutes", 10)), self._blank))

        hg = self.group(_("Alimentação"))
        self.uv = hg.info(_("Tensão da fonte"))
        self.temp = hg.info(_("Temperatura"))
        hg.row(_("Use a fonte oficial de {p}. Subtensão causa travamentos e corrompe o cartão SD.").format(p=_(sysinfo.psu_text())))
        self._tick()
        self.every(2, self._tick)

    def _tick(self):
        _ = self.win._
        cpu = sysinfo.cpu_info()
        self.freq.set_text(f"{cpu['cur_mhz']} MHz" if cpu["cur_mhz"] else _("não disponível"))
        uv = sysinfo.undervoltage()
        self.uv.set_text(_("sensor não disponível") if uv is None else (_("Subtensão detectada!") if uv else _("Normal")))
        t = sysinfo.temperature()
        self.temp.set_text(f"{t:.1f} °C" if t is not None else _("sensor não disponível"))

    def _gov(self, g):
        rc, out, err = util.admin("governor", g)
        self.pmsg.set_text(self.win._("Perfil aplicado.") if rc == 0
                           else self.win._("Falha: {msg}").format(msg=(err or out).strip()))

    def _blank(self, minutes):
        self.win.s["power"]["blank_minutes"] = int(minutes)
        self.win.save()
        util.run(["pkill", "-x", "swayidle"], timeout=3)
        util.spawn(["pionix-idle"])

    def _power(self, kind):
        _ = self.win._
        title = _("Desligar agora?") if kind == "poweroff" else _("Reiniciar agora?")
        if W.confirm(self.win, title, _("Aplicativos abertos serão fechados sem salvar."),
                     _("Desligar") if kind == "poweroff" else _("Reiniciar"), destructive=kind == "poweroff"):
            rc, out, err = util.admin(kind, timeout=20)
            if rc != 0:
                W.message(self.win, _("Falha"), (err or out).strip(), error=True)

    def on_show(self):
        GLib.idle_add(self._tick)
