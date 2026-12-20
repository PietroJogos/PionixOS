# SPDX-License-Identifier: MIT
"""Sistema (real hardware information) and Sobre (about Pionix OS)."""

import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .. import icons, svg, sysinfo, util  # noqa: E402
from . import widgets as W  # noqa: E402


def _bar(fraction):
    lb = Gtk.LevelBar()
    lb.set_min_value(0)
    lb.set_max_value(1)
    lb.set_value(max(0.0, min(1.0, fraction)))
    lb.set_size_request(180, 8)
    return lb


class SystemPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Sistema"), _("Informações reais do hardware e do sistema, atualizadas a cada 2 segundos."))
        self.win = win
        osi = sysinfo.os_info()
        hero = Gtk.Box(spacing=16)
        hero.get_style_context().add_class("px-hero")
        hero.pack_start(icons.app_image("pionix-about", 64), False, False, 0)
        hb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t = Gtk.Label(label=f"{osi['name']} {osi['version']} {osi['stage']}", xalign=0)
        t.get_style_context().add_class("px-hero-title")
        hb.pack_start(t, False, False, 0)
        hb.pack_start(Gtk.Label(label=sysinfo.board_model(), xalign=0), False, False, 0)
        hb.pack_start(Gtk.Label(label=_("Edição Desktop · experimental"), xalign=0), False, False, 0)
        hero.pack_start(hb, True, True, 0)
        self.append(hero)

        hw = self.group(_("Hardware"))
        cpu = sysinfo.cpu_info()
        hw.info(_("Placa"), sysinfo.board_model())
        hw.info(_("Processador"), _("{name} · {n} núcleos · {arch}").format(
            name=cpu["name"], n=cpu["cores"], arch=cpu["arch"]))
        self.freq = hw.info(_("Frequência da CPU"))
        self.cpu_use = hw.info(_("Uso da CPU"))
        self.mem = hw.info(_("Memória RAM"))
        self.mem_bar = _bar(0)
        hw.row(_("Uso de memória"), None, self.mem_bar)
        self.disk = hw.info(_("Armazenamento (sistema)"))
        self.disk_bar = _bar(0)
        hw.row(_("Uso do armazenamento"), None, self.disk_bar)
        dev, size = sysinfo.sd_card_size()
        hw.info(_("Cartão / disco"), f"{dev} · {util.human_bytes(size)}" if size else _("desconhecido"))
        self.temp = hw.info(_("Temperatura da CPU"))
        self.power = hw.info(_("Alimentação"))

        sw = self.group(_("Software"))
        sw.info(_("Sistema operacional"), f"{osi['name']} {osi['version']} {osi['stage']} ({osi['arch']})")
        sw.info(_("Kernel Linux"), osi["kernel"])
        sw.info(_("Área de trabalho"), _("Pionix Desktop {v} (labwc + GTK 3)").format(v=osi["version"]))
        sw.info(_("Compilado em"), osi["build"] or "-")
        sw.info(_("Base de compilação"), f"Buildroot {osi['buildroot']}" if osi["buildroot"] else "-")
        sw.info(_("Nome do computador"), osi["hostname"])
        self.uptime = sw.info(_("Tempo ligado"))

        tools = self.group(_("Diagnóstico"))
        self.diag_status = W.status_label("")
        b1 = W.button(_("Copiar resumo"), self.copy_summary)
        b2 = W.button(_("Exportar logs para o cartão"), self.export_logs)
        row = Gtk.Box(spacing=8)
        row.pack_start(b1, False, False, 0)
        row.pack_start(b2, False, False, 0)
        row.pack_start(self.diag_status, True, True, 0)
        tools.widget(row)
        tools.row(_("Os logs exportados ficam em /boot/pionix-logs (partição PIONIXBOOT), "
                    "legível em qualquer computador."))

        self._prev = None
        self.refresh()
        self.every(2, self.refresh)

    def refresh(self):
        _ = self.win._
        cpu = sysinfo.cpu_info()
        if cpu["cur_mhz"]:
            self.freq.set_text(_("{cur} MHz (máx. {max} MHz) · {gov}").format(
                cur=cpu["cur_mhz"], max=cpu["max_mhz"] or "?", gov=cpu["governor"] or "-"))
        else:
            self.freq.set_text(_("não disponível"))
        pct, self._prev = sysinfo.cpu_usage(self._prev)
        self.cpu_use.set_text(f"{pct:.0f} %")
        m = sysinfo.memory()
        if m["total"]:
            self.mem.set_text(_("{used} usados de {total}").format(
                used=util.human_bytes(m["used"]), total=util.human_bytes(m["total"])))
            self.mem_bar.set_value(m["used"] / m["total"])
        d = sysinfo.storage("/")
        if d and d["total"]:
            self.disk.set_text(_("{free} livres de {total}").format(
                free=util.human_bytes(d["free"]), total=util.human_bytes(d["total"])))
            self.disk_bar.set_value(d["used"] / d["total"])
        t = sysinfo.temperature()
        ctx = self.temp.get_style_context()
        for c in ("px-ok", "px-warn", "px-bad"):
            ctx.remove_class(c)
        if t is None:
            self.temp.set_text(_("sensor não disponível"))
        else:
            self.temp.set_text(f"{t:.1f} °C")
            ctx.add_class("px-ok" if t < 70 else ("px-warn" if t < 80 else "px-bad"))
        uv = sysinfo.undervoltage()
        self.power.set_text(_("sensor não disponível") if uv is None else
                            (_("Subtensão detectada!") if uv else _("Normal")))
        self.uptime.set_text(sysinfo.format_uptime(sysinfo.uptime_seconds(), _))

    def summary_text(self):
        osi = sysinfo.os_info()
        cpu = sysinfo.cpu_info()
        m = sysinfo.memory()
        d = sysinfo.storage("/") or {"free": 0, "total": 0}
        t = sysinfo.temperature()
        return "\n".join([
            f"{osi['name']} {osi['version']} {osi['stage']} ({osi['arch']})",
            f"Board: {sysinfo.board_model()}",
            f"CPU: {cpu['name']} x{cpu['cores']} {cpu['cur_mhz'] or '?'}/{cpu['max_mhz'] or '?'} MHz {cpu['governor'] or ''}",
            f"RAM: {util.human_bytes(m['used'])} / {util.human_bytes(m['total'])}",
            f"Root: {util.human_bytes(d['free'])} free / {util.human_bytes(d['total'])}",
            f"Temp: {t:.1f} C" if t is not None else "Temp: n/a",
            f"Kernel: {osi['kernel']}  Build: {osi['build']}",
        ])

    def copy_summary(self):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(self.summary_text(), -1)
        cb.store()
        self.diag_status.set_text(self.win._("Copiado."))

    def export_logs(self):
        self.diag_status.set_text(self.win._("Exportando…"))
        while Gtk.events_pending():
            Gtk.main_iteration()
        rc, out, err = util.admin("export-logs", timeout=60)
        self.diag_status.set_text(self.win._("Logs exportados para /boot/pionix-logs.") if rc == 0
                                  else self.win._("Falha: {msg}").format(msg=(err or out).strip()[:100]))


LIMITATIONS = [
    "Versão Alpha experimental: não é estável e pode perder configurações.",
    "A interface gráfica foi testada em emulação (QEMU); o teste em um Raspberry Pi 3 B+ "
    "ou Raspberry Pi 4 físico com monitor HDMI ainda é necessário.",
    "Aceleração 3D (Mesa vc4 / v3d) depende do hardware real; em caso de falha a sessão usa "
    "renderização por software (mais lenta).",
    "Wi-Fi e Bluetooth dependem do firmware Broadcom/Cypress e não foram testados em hardware real.",
    "O Pionix Browser (WebKitGTK) foi testado em emulação; sites pesados podem ficar lentos com 1 GB de RAM.",
    "Não há loja de aplicativos nem atualizações automáticas nesta versão.",
    "Aplicativos do Windows não são suportados nesta versão.",
]


class AboutPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Sobre"))
        self.win = win
        osi = sysinfo.os_info()
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hero.get_style_context().add_class("px-hero")
        img = Gtk.Image()
        pb = svg.render_file("/usr/share/pionix/logo/pionix-logo.svg", 96)
        if pb is not None:
            img.set_from_pixbuf(pb)
        hero.pack_start(img, False, False, 6)
        t = Gtk.Label(label="Pionix OS")
        t.get_style_context().add_class("px-hero-title")
        hero.pack_start(t, False, False, 0)
        hero.pack_start(Gtk.Label(label=_("Versão {v} {s}").format(v=osi["version"], s=osi["stage"])),
                        False, False, 0)
        hero.pack_start(Gtk.Label(label=_("Sistema operacional experimental para Raspberry Pi 3 Model B+ e Raspberry Pi 4 (ARM64)")),
                        False, False, 4)
        self.append(hero)

        g = self.group(_("Detalhes"))
        g.info(_("Nome"), "Pionix OS")
        g.info(_("Versão"), f"{osi['version']} {osi['stage']}")
        g.info(_("Edição"), _("Desktop (Pionix Desktop)"))
        g.info(_("Arquitetura"), osi["arch"])
        g.info(_("Kernel"), osi["kernel"])
        g.info(_("Compilação"), osi["build"] or "-")
        g.info(_("Projeto"), "https://github.com/PietroJogos/PionixOS")

        lim = self.group(_("Limitações conhecidas desta versão"))
        for text in LIMITATIONS:
            lim.row("• " + _(text))

        cr = self.group(_("Software livre"))
        cr.row(_("Pionix OS e sua arte (logotipo, ícones, cursores, papéis de parede) são originais e "
                 "distribuídos sob a licença MIT."))
        cr.row(_("Componentes de código aberto: Linux, BusyBox, glibc, labwc, wlroots, Wayland, GTK 3, "
                 "Mesa, Python, PyGObject, foot, iwd, BlueZ, ALSA, eudev, seatd, DejaVu e outros — cada um "
                 "sob sua própria licença (veja THIRD_PARTY_NOTICES.md e legal/ no repositório)."))
        cr.row(_("O firmware de inicialização do Raspberry Pi e o firmware Wi-Fi/Bluetooth são binários "
                 "redistribuíveis da Broadcom/Cypress, sob as licenças de seus fabricantes."))
        y = time.localtime().tm_year
        cr.row(f"© {y} PietroJogos " + _("e colaboradores do Pionix OS"))
