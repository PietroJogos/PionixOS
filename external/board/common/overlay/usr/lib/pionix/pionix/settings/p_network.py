# SPDX-License-Identifier: MIT
"""Rede: connection status, Ethernet, Wi-Fi (iwd) and Bluetooth (BlueZ)."""

import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import config, icons, net, util  # noqa: E402
from . import widgets as W  # noqa: E402

COUNTRIES = [("BR", "Brasil"), ("PT", "Portugal"), ("US", "Estados Unidos"), ("AR", "Argentina"),
             ("CL", "Chile"), ("CO", "Colômbia"), ("MX", "México"), ("ES", "Espanha"),
             ("GB", "Reino Unido"), ("DE", "Alemanha"), ("FR", "França"), ("00", "Mundial (restrito)")]


def _signal_text(dbm):
    if dbm >= -55:
        return "▂▄▆█"
    if dbm >= -67:
        return "▂▄▆"
    if dbm >= -78:
        return "▂▄"
    return "▂"


class NetworkPage(W.Page):
    def __init__(self, win):
        _ = win._
        super().__init__(_("Rede"), _("Ethernet, Wi-Fi, Bluetooth e acesso remoto (SSH/SFTP)."))
        self.win = win
        self.fg = config.palette(win.s)["fg"]
        self.status = self.group(_("Estado da conexão"))
        self.eth = self.group(_("Ethernet (cabo)"))
        self.wifi_g = self.group(_("Wi-Fi"))
        self.bt_g = self.group(_("Bluetooth"))
        self.ssh_g = self.group(_("Acesso remoto (SSH e SFTP)"),
                                _("Abra um terminal ou troque arquivos com este Raspberry Pi a partir de "
                                  "outro computador da mesma rede."))
        self.wifi = net.Wifi()
        self.bt = net.Bluetooth()
        self.wifi_dev = None
        self.bt_adapter = None
        self.msg = {"wifi": "", "bt": ""}
        self.refresh_status()
        self.build_wifi()
        self.build_bt()
        self.build_ssh()
        self.every(4, self.refresh_status)

    # ------------------------------------------------------------ status / ethernet
    def refresh_status(self):
        _ = self.win._
        kind, iface = net.summary()
        gw_if, gw = net.default_gateway()
        sig = repr((kind, iface, gw, net.dns_servers(), [(i["name"], i["up"], i["ipv4"]) for i in net.interfaces()]))
        if getattr(self, "_sig", None) == sig:
            return
        self._sig = sig
        self.status.clear()
        if kind == "offline":
            self.status.row(_("Sem conexão de rede"), _("Conecte um cabo de rede ou escolha uma rede Wi-Fi."),
                            icon=icons.ui_image("network-offline", 22, self.fg))
        else:
            self.status.row(_("Conectado via {k}").format(k=_("Ethernet") if kind == "ethernet" else _("Wi-Fi")),
                            _("Interface {i}").format(i=iface["name"]),
                            icon=icons.ui_image("ethernet" if kind == "ethernet" else "wifi", 22, self.fg))
            self.status.info(_("Endereço IP (IPv4)"), f"{iface['ipv4']} / {iface['netmask'] or '?'}")
            self.status.info(_("Gateway"), gw or "-")
            self.status.info(_("DNS"), ", ".join(net.dns_servers()) or "-")
        self.eth.clear()
        eths = [i for i in net.interfaces() if i["kind"] == "ethernet"]
        if not eths:
            self.eth.row(_("Nenhuma interface Ethernet encontrada."))
        for i in eths:
            st = (_("Cabo conectado") if i["carrier"] else _("Cabo desconectado"))
            self.eth.row(i["name"], f"{st} · MAC {i['mac']}" + (f" · IP {i['ipv4']}" if i["ipv4"] else ""),
                         W.button(_("Renovar endereço"), lambda n=i["name"]: self._renew(n)),
                         icon=icons.ui_image("ethernet", 20, self.fg))
        self.status.show_all()
        self.eth.show_all()

    def _renew(self, ifname):
        rc, out, err = util.admin("dhcp-renew", ifname)
        if rc != 0:
            W.message(self.win, self.win._("Falha ao renovar o endereço"), (err or out).strip(), error=True)
        GLib.timeout_add_seconds(3, lambda: (setattr(self, "_sig", None), self.refresh_status()) and False)

    # ------------------------------------------------------------ Wi-Fi
    def build_wifi(self):
        _ = self.win._
        g = self.wifi_g
        g.clear()
        if not self.wifi.available():
            # the raw D-Bus error goes to the log, not to the user
            print(f"pionix-settings: iwd unavailable: {(self.wifi.error or '').replace('GDBus.Error:', '')}", file=sys.stderr)
            g.row(_("Serviço de Wi-Fi indisponível"),
                  _("O serviço de Wi-Fi (iwd) não está em execução. Para investigar, use "
                    "“Exportar logs para o cartão” em Configurações > Sistema."),
                  icon=icons.ui_image("wifi-off", 22, self.fg))
            g.show_all()
            return
        devs = [d for d in self.wifi.devices()]
        if not devs:
            g.row(_("Nenhum adaptador Wi-Fi encontrado"),
                  _("No Raspberry Pi 3 B+ e no Pi 4 o Wi-Fi integrado precisa do firmware brcmfmac43455."),
                  icon=icons.ui_image("wifi-off", 22, self.fg))
            self._country_row(g)
            g.show_all()
            return
        d = devs[0]
        self.wifi_dev = d
        g.row(_("Wi-Fi"), _("Adaptador {n}").format(n=d["name"]),
              W.switch(d["powered"], self._wifi_power), icon=icons.ui_image("wifi", 22, self.fg))
        if d["powered"] and d["station"]:
            bar = Gtk.Box(spacing=8)
            bar.pack_start(W.button(_("Procurar redes"), self._scan), False, False, 0)
            if d["state"] == "connected":
                bar.pack_start(W.button(_("Desconectar"), self._disconnect), False, False, 0)
            self.wifi_msg = W.status_label(self.msg["wifi"])
            bar.pack_start(self.wifi_msg, True, True, 0)
            g.widget(bar)
            nets = self.wifi.networks(d["path"])
            if not nets:
                g.row(_("Nenhuma rede encontrada. Clique em “Procurar redes”."))
            for n in nets[:20]:
                secure = n["type"] in ("psk", "8021x", "sae")
                sub = f"{_signal_text(n['signal'])}  {n['signal']:.0f} dBm · " + \
                      (_("protegida") if secure else _("aberta"))
                if n["connected"]:
                    sub = _("Conectado") + " · " + sub
                elif n["known"]:
                    sub = _("Salva") + " · " + sub
                box = Gtk.Box(spacing=6)
                if not n["connected"]:
                    box.pack_start(W.button(_("Conectar"), lambda n=n: self._connect(n),
                                            suggested=n["known"]), False, False, 0)
                if n["known"]:
                    box.pack_start(W.button(_("Esquecer"), lambda n=n: self._forget(n)), False, False, 0)
                g.row(n["name"], sub, box,
                      icon=icons.ui_image("lock" if secure else "wifi", 18, self.fg))
        self._country_row(g)
        g.show_all()

    def _country_row(self, g):
        _ = self.win._
        cur = util.read_first("/etc/pionix/wifi-country") or "BR"
        g.row(_("País / região do Wi-Fi"), _("Define os canais e a potência permitidos."),
              W.combo([(c, f"{_(n)} ({c})") for c, n in COUNTRIES], cur,
                      lambda c: util.admin("wifi-country", c)))

    def _wifi_power(self, on):
        if self.wifi_dev:
            self.wifi.set_powered(self.wifi_dev["path"], on)
            GLib.timeout_add(800, lambda: self.build_wifi() and False)

    def _scan(self):
        self.msg["wifi"] = self.win._("Procurando redes…")
        self.wifi_msg.set_text(self.msg["wifi"])
        self.wifi.scan(self.wifi_dev["path"])

        def done():
            self.msg["wifi"] = ""
            self.build_wifi()
            return False
        GLib.timeout_add_seconds(5, done)

    def _connect(self, n):
        _ = self.win._
        pw = ""
        if n["type"] in ("psk", "sae") and not n["known"]:
            pw = W.ask_text(self.win, _("Senha do Wi-Fi"), _("Senha da rede “{n}”:").format(n=n["name"]), secret=True)
            if pw is None:
                return
        elif n["type"] == "8021x":
            W.message(self.win, _("Rede corporativa (802.1X)"),
                      _("Redes 802.1X/WPA-Enterprise ainda não são suportadas por esta versão."), error=True)
            return
        self.msg["wifi"] = _("Conectando a “{n}”…").format(n=n["name"])
        self.wifi_msg.set_text(self.msg["wifi"])

        def done(ok, message):
            self.msg["wifi"] = _("Conectado.") if ok else _("Falha: {m}").format(m=message)
            GLib.idle_add(lambda: self.build_wifi() and False)
        self.wifi.connect(n["path"], pw, done)

    def _disconnect(self):
        self.wifi.disconnect(self.wifi_dev["path"])
        GLib.timeout_add(800, lambda: self.build_wifi() and False)

    def _forget(self, n):
        if W.confirm(self.win, self.win._("Esquecer rede"),
                     self.win._("Remover a senha salva de “{n}”?").format(n=n["name"]), self.win._("Esquecer"), True):
            self.wifi.forget(n["name"])
            self.build_wifi()

    # ------------------------------------------------------------ Bluetooth
    def build_bt(self):
        _ = self.win._
        g = self.bt_g
        g.clear()
        if not self.bt.bus:
            g.row(_("Barramento do sistema (D-Bus) indisponível."))
            g.show_all()
            return
        ads = self.bt.adapters()
        if not ads and self.bt.error:
            print(f"pionix-settings: bluetoothd unavailable: {(self.bt.error or '').replace('GDBus.Error:', '')}", file=sys.stderr)
            g.row(_("Serviço de Bluetooth indisponível"),
                  _("O serviço bluetoothd não está em execução. Para investigar, use "
                    "“Exportar logs para o cartão” em Configurações > Sistema."),
                  icon=icons.ui_image("bluetooth", 22, self.fg))
            g.show_all()
            return
        if not ads:
            g.row(_("Nenhum adaptador Bluetooth encontrado"),
                  _("No Raspberry Pi 3 B+ e no Pi 4 o Bluetooth integrado usa o firmware BCM4345C0 (incluído)."),
                  icon=icons.ui_image("bluetooth", 22, self.fg))
            g.show_all()
            return
        a = ads[0]
        self.bt_adapter = a
        g.row(_("Bluetooth"), f"{a['name']} · {a['address']}", W.switch(a["powered"], self._bt_power),
              icon=icons.ui_image("bluetooth", 22, self.fg))
        if a["powered"]:
            bar = Gtk.Box(spacing=8)
            bar.pack_start(W.button(_("Parar busca") if a["discovering"] else _("Procurar dispositivos"),
                                    self._bt_scan), False, False, 0)
            self.bt_msg = W.status_label(self.msg["bt"])
            bar.pack_start(self.bt_msg, True, True, 0)
            g.widget(bar)
            devs = self.bt.devices()
            if not devs:
                g.row(_("Nenhum dispositivo. Coloque o aparelho em modo de pareamento e procure."))
            for d in devs[:25]:
                state = _("Conectado") if d["connected"] else (_("Pareado") if d["paired"] else _("Disponível"))
                box = Gtk.Box(spacing=6)
                if d["connected"]:
                    box.pack_start(W.button(_("Desconectar"), lambda d=d: self._bt_do("disconnect", d)), False, False, 0)
                elif d["paired"]:
                    box.pack_start(W.button(_("Conectar"), lambda d=d: self._bt_do("connect", d), suggested=True),
                                   False, False, 0)
                else:
                    box.pack_start(W.button(_("Parear"), lambda d=d: self._bt_do("pair", d), suggested=True),
                                   False, False, 0)
                if d["paired"]:
                    box.pack_start(W.button(_("Remover"), lambda d=d: self._bt_remove(d)), False, False, 0)
                g.row(d["name"], f"{state} · {d['address']}", box,
                      icon=icons.ui_image("bluetooth", 18, self.fg))
        g.show_all()

    def _bt_power(self, on):
        if self.bt_adapter:
            self.bt.set_powered(self.bt_adapter["path"], on)
            GLib.timeout_add(800, lambda: self.build_bt() and False)

    def _bt_scan(self):
        a = self.bt_adapter
        on = not a["discovering"]
        self.bt.discovery(a["path"], on)
        if on:
            GLib.timeout_add_seconds(25, lambda: (self.bt.discovery(a["path"], False), self.build_bt()) and False)
            GLib.timeout_add_seconds(6, lambda: self.build_bt() and False)
            GLib.timeout_add_seconds(12, lambda: self.build_bt() and False)
        GLib.timeout_add(800, lambda: self.build_bt() and False)

    def _bt_do(self, action, d):
        _ = self.win._
        self.msg["bt"] = {"pair": _("Pareando com “{n}”…"), "connect": _("Conectando a “{n}”…"),
                          "disconnect": _("Desconectando…")}[action].format(n=d["name"])
        self.bt_msg.set_text(self.msg["bt"])

        def done(ok, message):
            self.msg["bt"] = _("Concluído.") if ok else _("Falha: {m}").format(m=message)
            GLib.idle_add(lambda: self.build_bt() and False)
        if action == "pair":
            self.bt.pair_and_connect(d["path"], done)
        elif action == "connect":
            self.bt.connect(d["path"], done)
        else:
            self.bt.disconnect(d["path"], done)

    def _bt_remove(self, d):
        if W.confirm(self.win, self.win._("Remover dispositivo"),
                     self.win._("Esquecer o pareamento com “{n}”?").format(n=d["name"]), self.win._("Remover"), True):
            self.bt.remove(self.bt_adapter["path"], d["path"])
            self.build_bt()

    # ------------------------------------------------------------ SSH / SFTP
    def _ssh_status(self):
        rc, out, _err = util.admin("ssh", "status", timeout=15)
        st = dict(line.split("=", 1) for line in out.splitlines() if "=" in line) if rc == 0 else {}
        return {k: st.get(k) == "yes" for k in ("enabled", "running", "password", "keys")}, rc == 0

    def build_ssh(self):
        _ = self.win._
        g = self.ssh_g
        g.clear()
        st, ok = self._ssh_status()
        if not ok:
            g.row(_("Estado do servidor SSH indisponível"),
                  _("Não foi possível consultar o serviço (pionix-admin)."))
            g.show_all()
            return False
        if st["running"]:
            sub = _("Ligado · porta 22 · SFTP ativo")
        elif st["enabled"]:
            sub = _("Ativado, mas o serviço não está em execução (veja Sistema > Diagnóstico)")
        else:
            sub = _("Desligado")
        g.row(_("Servidor SSH"), sub, W.switch(st["enabled"], self._ssh_toggle),
              icon=icons.ui_image("terminal", 22, self.fg))
        g.row(_("Senha do usuário pionix"),
              _("Definida") if st["password"] else
              _("Não definida: necessária para entrar por SSH/SFTP (o login automático na tela continua sem senha)"),
              W.button(_("Alterar senha") if st["password"] else _("Definir senha"), self._ssh_password),
              icon=icons.ui_image("lock", 20, self.fg))
        if st["running"]:
            ips = [i["ipv4"] for i in net.interfaces() if i["ipv4"]]
            ip = ips[0] if ips else _("<endereço IP>")
            g.info(_("Terminal"), f"ssh pionix@{ip}")
            g.info(_("Arquivos (SFTP)"), f"sftp://pionix@{ip}")
            fp = self._fingerprint()
            if fp:
                g.info(_("Impressão digital da chave (confira no primeiro acesso)"), fp)
        g.widget(W.status_label(_("Use somente em redes de confiança. O usuário root não pode entrar por SSH "
                                  "e senhas vazias são recusadas.")))
        g.show_all()
        return False

    @staticmethod
    def _fingerprint():
        rc, out, _err = util.run(["ssh-keygen", "-l", "-f", "/etc/ssh/ssh_host_ed25519_key.pub"])
        parts = out.split()
        return f"{parts[1]} (ED25519)" if rc == 0 and len(parts) > 1 else ""

    def _ssh_password(self):
        _ = self.win._
        pw = W.new_password(self.win, _("Senha do usuário pionix"),
                            _("Esta senha será pedida ao entrar por SSH ou SFTP. Use pelo menos 8 caracteres."))
        if pw is None:
            return False
        rc, out, err = util.admin("set-password", input_text=pw + "\n")
        if rc != 0:
            W.message(self.win, _("Não foi possível definir a senha"), (err or out).strip(), error=True)
        GLib.idle_add(self.build_ssh)
        return rc == 0

    def _ssh_toggle(self, on):
        _ = self.win._
        st, _ok = self._ssh_status()
        if on == st["enabled"]:
            return
        if on and not st["password"] and not st["keys"]:
            if not self._ssh_password():
                GLib.idle_add(self.build_ssh)
                return
        rc, out, err = util.admin("ssh", "on" if on else "off", timeout=90)
        if rc != 0:
            W.message(self.win, _("Falha no servidor SSH"), (err or out).strip(), error=True)
        GLib.idle_add(self.build_ssh)
