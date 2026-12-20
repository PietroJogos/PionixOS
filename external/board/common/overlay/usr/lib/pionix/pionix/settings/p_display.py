# SPDX-License-Identifier: MIT
"""Tela: resolution, refresh rate, scale, orientation (wlr-randr, live) and
HDMI options of the Raspberry Pi firmware (/boot/config.txt, next boot)."""

import json
import re

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import config, util  # noqa: E402
from . import widgets as W  # noqa: E402

SCALES = [1.0, 1.25, 1.5, 1.75, 2.0]
TEXT_SCALES = [0.9, 1.0, 1.1, 1.25, 1.5]
BOOT_MODES = ["", "1920x1080@60", "1680x1050@60", "1600x900@60", "1366x768@60",
              "1280x1024@60", "1280x720@60", "1024x768@60"]


def outputs():
    """Outputs as reported by wlr-randr (JSON if supported, text otherwise)."""
    rc, out, _ = util.run(["wlr-randr", "--json"], timeout=5)
    if rc == 0 and out.strip().startswith("["):
        try:
            data = json.loads(out)
            res = []
            for o in data:
                modes = [{"w": m["width"], "h": m["height"], "r": float(m["refresh"]),
                          "preferred": m.get("preferred", False), "current": m.get("current", False)}
                         for m in o.get("modes", [])]
                res.append({"name": o["name"], "desc": o.get("description", ""),
                            "enabled": o.get("enabled", True), "modes": modes,
                            "scale": float(o.get("scale", 1.0)), "transform": o.get("transform", "normal")})
            return res
        except (ValueError, KeyError, TypeError):
            pass
    rc, out, _ = util.run(["wlr-randr"], timeout=5)
    if rc != 0:
        return []
    res, cur = [], None
    for line in out.splitlines():
        if line and not line.startswith(" "):
            name, _, desc = line.partition(" ")
            cur = {"name": name, "desc": desc.strip('"'), "enabled": True, "modes": [],
                   "scale": 1.0, "transform": "normal"}
            res.append(cur)
        elif cur is not None:
            m = re.match(r"\s+(\d+)x(\d+) px, ([\d.]+) Hz(.*)", line)
            if m:
                flags = m.group(4)
                cur["modes"].append({"w": int(m.group(1)), "h": int(m.group(2)), "r": float(m.group(3)),
                                     "preferred": "preferred" in flags, "current": "current" in flags})
            elif "Scale:" in line:
                cur["scale"] = float(line.split(":", 1)[1])
            elif "Transform:" in line:
                cur["transform"] = line.split(":", 1)[1].strip()
            elif "Enabled:" in line:
                cur["enabled"] = "yes" in line
    return res


def read_bootcfg():
    cfg = {}
    for line in util.read_text("/boot/config.txt").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    m = re.search(r"\bvideo=HDMI-A-[12]:(\S+)", util.read_text("/boot/cmdline.txt"))
    cfg["video"] = m.group(1) if m else ""
    return cfg


class DisplayPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Tela"), _("Resolução, taxa de atualização e escala são aplicadas na hora; "
                                      "as opções HDMI valem a partir da próxima inicialização."))
        self.win = win
        self.outs = []
        self.mon = self.group(_("Monitor"))
        self.status = W.status_label("")
        self.append(self.status)
        self._build_monitor()

        g = self.group(_("Aparência"))
        ts = float(win.s.get("text_scale", 1.0))
        g.row(_("Tamanho do texto"), _("Vale para aplicativos abertos depois da mudança."),
              W.combo([(v, f"{int(v * 100)} %") for v in TEXT_SCALES], ts, self._text_scale))
        g.row(_("Tamanho do cursor"), None,
              W.combo([(24, _("Normal")), (32, _("Grande")), (48, _("Muito grande"))],
                      int(win.s.get("cursor_size", 24)), self._cursor))

        self.boot = read_bootcfg()
        h = self.group(_("HDMI (Raspberry Pi)"), _("Gravado em /boot/config.txt e /boot/cmdline.txt. "
                                                    "Reinicie para aplicar."))
        self.pending = {}
        h.row(_("Forçar saída HDMI"), _("Envia imagem mesmo se o monitor não for detectado."),
              W.switch(self.boot.get("hdmi_force_hotplug") == "1",
                       lambda v: self.pending.__setitem__("hdmi_force_hotplug", "1" if v else "0")))
        h.row(_("Modo do sinal"), None,
              W.combo([("", _("Automático")), ("2", _("HDMI (com áudio)")), ("1", _("DVI (sem áudio)"))],
                      self.boot.get("hdmi_drive", ""),
                      lambda v: self.pending.__setitem__("hdmi_drive", v)))
        h.row(_("Reforço do sinal (boost)"), _("Use 4 a 7 com cabos longos ou imagem instável."),
              W.combo([("", _("Automático"))] + [(str(i), str(i)) for i in range(0, 12)],
                      self.boot.get("config_hdmi_boost", ""),
                      lambda v: self.pending.__setitem__("config_hdmi_boost", v)))
        h.row(_("Compensar bordas cortadas (overscan)"), _("Ative se a imagem ultrapassar a tela da TV."),
              W.switch(self.boot.get("disable_overscan", "1") == "0",
                       lambda v: self.pending.__setitem__("disable_overscan", "0" if v else "1")))
        h.row(_("Resolução na inicialização"), _("Força um modo de vídeo no kernel (KMS)."),
              W.combo([(m, m or _("Automática (EDID do monitor)")) for m in BOOT_MODES],
                      self.boot.get("video", ""), lambda v: self.pending.__setitem__("video", v)))
        self.hdmi_status = W.status_label("")
        bb = Gtk.Box(spacing=8)
        bb.pack_start(W.button(_("Salvar opções HDMI"), self._save_hdmi, suggested=True), False, False, 0)
        bb.pack_start(self.hdmi_status, True, True, 0)
        h.widget(bb)

    # ------------------------------------------------------------ live outputs
    def _build_monitor(self):
        _ = self.win._
        self.mon.clear()
        self.outs = outputs()
        if not self.outs:
            self.mon.row(_("Nenhum monitor detectado pelo compositor."),
                         _("Esta página precisa da sessão gráfica (wlr-randr)."))
            return
        o = next((x for x in self.outs if x["enabled"]), self.outs[0])
        self.out = o
        self.mon.info(_("Saída"), f"{o['name']} — {o['desc']}")
        cur = next((m for m in o["modes"] if m["current"]), o["modes"][0] if o["modes"] else None)
        res = []
        for m in o["modes"]:
            key = (m["w"], m["h"])
            if key not in res:
                res.append(key)
        res.sort(key=lambda r: r[0] * r[1], reverse=True)
        self.sel_res = (cur["w"], cur["h"]) if cur else res[0]
        self.sel_rate = cur["r"] if cur else 60.0
        pref = next((m for m in o["modes"] if m["preferred"]), None)
        label = lambda r: f"{r[0]} × {r[1]}" + (f"  ({_('recomendada')})" if pref and (pref['w'], pref['h']) == r else "")  # noqa: E731
        self.mon.row(_("Resolução"), None, W.combo([(r, label(r)) for r in res], self.sel_res, self._res_changed))
        self.rate_combo = Gtk.ComboBoxText()
        self.mon.row(_("Taxa de atualização"), None, self.rate_combo)
        self._fill_rates()
        self.rate_combo.connect("changed", self._rate_changed)
        self.sel_scale = o["scale"]
        self.mon.row(_("Escala da interface"), _("Aumenta todos os elementos da tela."),
                     W.combo([(v, f"{int(v * 100)} %") for v in SCALES],
                             min(SCALES, key=lambda v: abs(v - o["scale"])), self._scale_changed))
        self.sel_tf = o["transform"]
        self.mon.row(_("Orientação"), None,
                     W.combo([("normal", _("Paisagem")), ("90", _("Retrato (90°)")),
                              ("180", _("Paisagem invertida")), ("270", _("Retrato (270°)"))],
                             o["transform"], lambda v: setattr(self, "sel_tf", v)))
        self.mon.widget(W.button(_("Aplicar"), self._apply, suggested=True))
        self.mon.show_all()

    def _fill_rates(self):
        self.rate_combo.remove_all()
        rates = sorted({m["r"] for m in self.out["modes"] if (m["w"], m["h"]) == self.sel_res}, reverse=True)
        self.rates = rates
        best = 0
        for i, r in enumerate(rates):
            self.rate_combo.append(str(i), f"{r:.2f} Hz")
            if abs(r - self.sel_rate) < 0.01:
                best = i
        if rates:
            self.rate_combo.set_active(best)
            self.sel_rate = rates[best]

    def _res_changed(self, r):
        self.sel_res = r
        self._fill_rates()

    def _rate_changed(self, c):
        i = c.get_active()
        if 0 <= i < len(self.rates):
            self.sel_rate = self.rates[i]

    def _scale_changed(self, v):
        self.sel_scale = v

    def _apply(self):
        _ = self.win._
        cur = next((m for m in self.out["modes"] if m["current"]), None)
        revert = {"output": self.out["name"],
                  "mode": f"{cur['w']}x{cur['h']}@{cur['r']:.3f}Hz" if cur else "",
                  "scale": self.out["scale"], "transform": self.out["transform"]}
        old = dict(self.win.s["display"])
        mode = f"{self.sel_res[0]}x{self.sel_res[1]}@{self.sel_rate:.3f}Hz"
        self.win.s["display"] = {"output": self.out["name"], "mode": mode,
                                 "scale": self.sel_scale, "transform": self.sel_tf}
        ok, msg = config.apply_display(self.win.s)
        if not ok:
            self.win.s["display"] = old
            self.status.set_text(_("Não foi possível aplicar: {msg}").format(msg=msg))
            return
        if self._keep_dialog():
            self.win.save()
            self.status.set_text(_("Configuração de tela salva."))
        else:
            self.win.s["display"] = revert
            config.apply_display(self.win.s)
            self.win.s["display"] = old
            self.status.set_text(_("Configuração anterior restaurada."))
        GLib.timeout_add(600, lambda: self._build_monitor() and False)

    def _keep_dialog(self):
        _ = self.win._
        d = Gtk.MessageDialog(transient_for=self.win, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.NONE, text=_("Manter esta configuração de tela?"))
        d.add_button(_("Reverter"), Gtk.ResponseType.CANCEL)
        d.add_button(_("Manter"), Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
        left = {"n": 15}

        def tick():
            left["n"] -= 1
            d.format_secondary_text(_("Revertendo automaticamente em {n} s.").format(n=left["n"]))
            if left["n"] <= 0:
                d.response(Gtk.ResponseType.CANCEL)
                return False
            return True
        d.format_secondary_text(_("Revertendo automaticamente em {n} s.").format(n=left["n"]))
        t = GLib.timeout_add_seconds(1, tick)
        r = d.run()
        GLib.source_remove(t) if left["n"] > 0 else None
        d.destroy()
        return r == Gtk.ResponseType.OK

    # ------------------------------------------------------------ appearance
    def _text_scale(self, v):
        self.win.s["text_scale"] = v
        self.win.save()

    def _cursor(self, v):
        self.win.s["cursor_size"] = int(v)
        self.win.save(compositor=True)

    # ------------------------------------------------------------ HDMI
    def _save_hdmi(self):
        _ = self.win._
        if not self.pending:
            self.hdmi_status.set_text(_("Nada para salvar."))
            return
        errors = []
        for k, v in self.pending.items():
            rc, out, err = util.admin("bootcfg", k, v or "-")
            if rc != 0:
                errors.append(f"{k}: {(err or out).strip()}")
        self.pending = {}
        if errors:
            self.hdmi_status.set_text(_("Falha: {msg}").format(msg="; ".join(errors)[:160]))
        else:
            self.hdmi_status.set_text(_("Salvo. Reinicie o Raspberry Pi para aplicar."))
