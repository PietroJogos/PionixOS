# SPDX-License-Identifier: MIT
"""Pionix Gerenciador de dispositivos: the hardware the kernel sees, by
category, with name, manufacturer, model, hardware ID, driver, state and
diagnostics.

Sources: sysfs (/sys/class, /sys/bus), /proc (cpuinfo, meminfo,
bus/input/devices, asound), the device tree, EDID of the monitors and the
hwdata ID lists (usb.ids, pnp.ids). The list follows hot-plug through udev
(GUdev); without GUdev it is checked every 3 seconds.
"""

import glob
import os
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from . import config, icons, livetheme, sysinfo, util  # noqa: E402
from .i18n import Translator  # noqa: E402

try:
    gi.require_version("GUdev", "1.0")
    from gi.repository import GUdev  # noqa: E402
except (ValueError, ImportError):
    GUdev = None

UDEV_SUBSYSTEMS = ["usb", "sound", "net", "block", "input", "drm", "bluetooth", "rfkill", "hidraw"]
HWDATA = "/usr/share/hwdata"


# ------------------------------------------------------------------ helpers
def rd(path):
    return util.read_first(path)


def link_name(path):
    try:
        return os.path.basename(os.path.realpath(path)) if os.path.exists(path) else ""
    except OSError:
        return ""


def driver_of(dev):
    """Kernel driver bound to a sysfs device directory (following parents
    up to 3 levels, as interfaces and children often carry it)."""
    d = os.path.realpath(dev)
    for _i in range(4):
        n = link_name(os.path.join(d, "driver"))
        if n:
            return n
        d = os.path.dirname(d)
    return ""


def module_of(dev):
    d = os.path.realpath(dev)
    for _i in range(4):
        m = link_name(os.path.join(d, "driver", "module"))
        if m:
            return m
        d = os.path.dirname(d)
    return ""


def dt_compatible(dev):
    t = util.read_text(os.path.join(os.path.realpath(dev), "of_node", "compatible"))
    return ", ".join(x for x in t.split("\0") if x)


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return ""


_ids = {}


def usb_ids():
    """{vid: (vendor, {pid: product})} from hwdata's usb.ids."""
    if "usb" in _ids:
        return _ids["usb"]
    db = {}
    cur = None
    try:
        with open(os.path.join(HWDATA, "usb.ids"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                if line.startswith("C "):
                    break  # device classes follow; not needed
                if not line.startswith("\t"):
                    vid, _sp, name = line.strip().partition("  ")
                    cur = (name, {})
                    db[vid.lower()] = cur
                elif cur is not None and not line.startswith("\t\t"):
                    pid, _sp, name = line.strip().partition("  ")
                    cur[1][pid.lower()] = name
    except OSError:
        pass
    _ids["usb"] = db
    return db


def pnp_vendor(code):
    if "pnp" not in _ids:
        db = {}
        try:
            with open(os.path.join(HWDATA, "pnp.ids"), encoding="utf-8", errors="replace") as f:
                for line in f:
                    k, _t, v = line.rstrip("\n").partition("\t")
                    if len(k) == 3:
                        db[k] = v
        except OSError:
            pass
        _ids["pnp"] = db
    return _ids["pnp"].get(code, "")


def edid_info(path):
    try:
        with open(path, "rb") as f:
            e = f.read()
    except OSError:
        return {}
    if len(e) < 128 or e[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return {}
    v = (e[8] << 8) | e[9]
    code = "".join(chr(((v >> s) & 0x1F) + 64) for s in (10, 5, 0))
    product = e[10] | (e[11] << 8)
    name = serial = ""
    for off in (54, 72, 90, 108):
        blk = e[off:off + 18]
        if blk[:3] == b"\x00\x00\x00" and blk[3] in (0xFC, 0xFF):
            txt = blk[5:].split(b"\n")[0].decode("ascii", "replace").strip()
            if blk[3] == 0xFC:
                name = txt
            else:
                serial = txt
    return {"code": code, "vendor": pnp_vendor(code) or code, "product": f"{product:04X}",
            "name": name, "serial": serial, "year": 1990 + e[17] if e[17] else None,
            "size": f"{e[21]}×{e[22]} cm" if e[21] and e[22] else ""}


# ------------------------------------------------------------------ device model
class Dev:
    def __init__(self, cat, name, **kw):
        self.cat = cat
        self.name = name or "?"
        self.vendor = kw.get("vendor", "")
        self.model = kw.get("model", "")
        self.hwid = kw.get("hwid", "")
        self.driver = kw.get("driver", "")
        self.state = kw.get("state", "")
        self.problem = kw.get("problem", "")
        self.details = kw.get("details", [])
        self.path = kw.get("path", "")

    def key(self):
        return (self.cat, self.name, self.hwid, self.path, self.state, self.problem, self.driver)


def scan(_):
    """Every device in its category; _ is the translator."""
    out = []
    out += cpu(_)
    out += ram(_)
    out += gpu(_)
    out += audio(_)
    out += usb(_)
    out += bluetooth(_)
    out += network(_)
    out += storage(_)
    out += monitors(_)
    out += inputs(_)
    out += unknown(_)
    return out


def board_revision():
    """Raspberry Pi revision code (new-style), e.g. 0xa020d3 / 0xc03111."""
    raw = b""
    try:
        with open("/proc/device-tree/system/linux,revision", "rb") as f:
            raw = f.read(4)
    except OSError:
        pass
    if len(raw) == 4:
        return int.from_bytes(raw, "big")
    for line in util.read_text("/proc/cpuinfo").splitlines():
        if line.startswith("Revision"):
            try:
                return int(line.split(":")[1].strip(), 16)
            except ValueError:
                pass
    return None


MAKERS = {0: "Sony UK", 1: "Egoman", 2: "Embest", 3: "Sony Japan", 4: "Embest", 5: "Stadium"}


def cpu(_):
    ci = sysinfo.cpu_info()
    text = util.read_text("/proc/cpuinfo")
    impl = part = ""
    for line in text.splitlines():
        if line.startswith("CPU implementer") and not impl:
            impl = line.split(":", 1)[1].strip()
        if line.startswith("CPU part") and not part:
            part = line.split(":", 1)[1].strip()
    online = rd("/sys/devices/system/cpu/online")
    det = [(_("Núcleos"), str(ci["cores"])), (_("Núcleos ativos"), online or "?"),
           (_("Arquitetura"), ci["arch"]), (_("Placa"), sysinfo.board_model())]
    if ci.get("max_mhz"):
        det.append((_("Frequência máxima"), f"{ci['max_mhz']} MHz"))
    if ci.get("cur_mhz"):
        det.append((_("Frequência atual"), f"{ci['cur_mhz']} MHz"))
    if ci.get("governor"):
        det.append((_("Política de frequência"), ci["governor"]))
    t = sysinfo.temperature()
    if t is not None:
        det.append((_("Temperatura"), f"{t:.1f} °C"))
    uv = sysinfo.undervoltage()
    problem = _("A placa detectou tensão baixa: use uma fonte adequada.") if uv else ""
    drv = rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    return [Dev("cpu", ci["name"], vendor="Arm Ltd." if impl.lower() == "0x41" else impl,
                model=ci["name"], hwid=f"MIDR implementer={impl} part={part}",
                driver=drv or _("nenhum (frequência fixa)"),
                state=_("Funcionando"), problem=problem, details=det, path="/sys/devices/system/cpu")]


def ram(_):
    m = sysinfo.memory()
    rev = board_revision()
    det = [(_("Total visível para o sistema"), human_bytes(m["total"])),
           (_("Disponível agora"), human_bytes(m["available"]))]
    vendor = model = hwid = ""
    if rev is not None and rev & (1 << 23):
        sizes = {0: "256 MB", 1: "512 MB", 2: "1 GB", 3: "2 GB", 4: "4 GB", 5: "8 GB", 6: "16 GB"}
        det.append((_("Memória instalada (código da placa)"), sizes.get((rev >> 20) & 7, "?")))
        vendor = _("Fabricante da placa: {m}").format(m=MAKERS.get((rev >> 16) & 0xF, "?"))
        hwid = f"revision 0x{rev:06x}"
        ptype = (rev >> 4) & 0xFF
        model = {0x0D: "LPDDR2 (Raspberry Pi 3 B+)", 0x11: "LPDDR4 (Raspberry Pi 4)",
                 0x13: "LPDDR4 (Raspberry Pi 400)"}.get(ptype, "SDRAM")
    mi = {}
    for line in util.read_text("/proc/meminfo").splitlines():
        f = line.split()
        if len(f) >= 2 and f[1].isdigit():
            mi[f[0].rstrip(":")] = int(f[1]) * 1024
    if mi.get("CmaTotal"):
        det.append((_("Reservada para vídeo/GPU (CMA)"), human_bytes(mi["CmaTotal"])))
    if mi.get("SwapTotal"):
        det.append((_("Memória comprimida (zram)"), human_bytes(mi["SwapTotal"])))
    return [Dev("ram", _("Memória RAM"), vendor=vendor, model=model, hwid=hwid, driver="—",
                state=_("Funcionando"), details=det, path="/proc/meminfo")]


def gpu(_):
    out = []
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]")):
        dev = os.path.join(card, "device")
        drv = driver_of(dev)
        comp = dt_compatible(dev)
        name = {"vc4-drm": "Broadcom VideoCore (vc4, tela e 3D)", "v3d": "Broadcom VideoCore VI 3D (v3d)",
                "virtio-pci": "VirtIO GPU", "virtio_gpu": "VirtIO GPU"}.get(drv, drv or os.path.basename(card))
        det = [(_("Nó"), "/dev/dri/" + os.path.basename(card))]
        if comp:
            det.append((_("Compatível (device tree)"), comp))
        conns = [os.path.basename(c).split("-", 1)[1] for c in glob.glob(card + "-*")]
        if conns:
            det.append((_("Saídas"), ", ".join(sorted(conns))))
        out.append(Dev("gpu", name, vendor="Broadcom" if "brcm" in comp or drv.startswith(("vc4", "v3d")) else "",
                       model=comp.split(",")[1].split()[0] if "," in comp else drv, hwid=comp or drv,
                       driver=drv or _("nenhum"), state=_("Funcionando") if drv else _("Sem driver"),
                       problem="" if drv else _("Nenhum driver carregado para este dispositivo."),
                       details=det, path=os.path.realpath(dev)))
    if not out:
        out.append(Dev("gpu", _("Nenhuma GPU com driver"), state=_("Renderização por software"),
                       problem=_("O sistema desenha a tela com o processador (mais lento)."), driver="—"))
    return out


def audio(_):
    out = []
    names = {}
    for line in util.read_text("/proc/asound/cards").splitlines():
        line = line.strip()
        if line[:1].isdigit() and "[" in line:
            n = line.split()[0]
            names[n] = line.split("]:", 1)[1].strip() if "]:" in line else line
    for card in sorted(glob.glob("/sys/class/sound/card[0-9]*")):
        n = os.path.basename(card)[4:]
        cid = rd(f"{card}/id")
        dev = os.path.join(card, "device")
        drv = driver_of(dev)
        vid = rd(os.path.join(dev, "..", "idVendor")) or rd(os.path.join(dev, "idVendor"))
        pid = rd(os.path.join(dev, "..", "idProduct")) or rd(os.path.join(dev, "idProduct"))
        label = {"Headphones": _("Saída de fone (P2, 3,5 mm)")}.get(cid, "")
        if cid.startswith("vc4hdmi"):
            label = _("Áudio HDMI {n}").format(n=int(cid[7:] or 0) + 1)
        plays = sorted(os.path.basename(p) for p in glob.glob(f"/proc/asound/card{n}/pcm*p"))
        caps = sorted(os.path.basename(p) for p in glob.glob(f"/proc/asound/card{n}/pcm*c"))
        det = [(_("Placa ALSA"), f"card{n} ({cid})"), (_("Nome no kernel"), names.get(n, cid)),
               (_("Saídas (PCM)"), str(len(plays))), (_("Entradas (PCM)"), str(len(caps)))]
        problem = ""
        if cid.startswith("vc4hdmi"):
            conn = [c for c in glob.glob("/sys/class/drm/card*-HDMI-A-*") if rd(f"{c}/status") == "connected"]
            if not conn:
                problem = _("Nenhum monitor HDMI conectado: esta saída não tem para onde enviar o som.")
        busy = any("RUNNING" in util.read_text(f) for f in glob.glob(f"/proc/asound/card{n}/pcm*p/sub*/status"))
        out.append(Dev("audio", label or names.get(n, cid), vendor=usb_vendor_name(vid) if vid else "Broadcom",
                       model=names.get(n, cid), hwid=f"USB {vid}:{pid}" if vid else (dt_compatible(dev) or cid),
                       driver=drv or module_of(dev) or "?",
                       state=_("Tocando agora") if busy else _("Pronto"), problem=problem, details=det,
                       path=os.path.realpath(card)))
    if not out:
        out.append(Dev("audio", _("Nenhuma placa de som"), state=_("Não encontrada"),
                       problem=_("O kernel não registrou nenhuma placa de som (verifique dtparam=audio=on)."),
                       driver="—"))
    return out


def usb_vendor_name(vid):
    return usb_ids().get((vid or "").lower(), ("",))[0]


USB_CLASSES = {"01": "Áudio", "02": "Comunicação", "03": "HID (teclado/mouse)", "06": "Imagem", "07": "Impressora",
               "08": "Armazenamento", "09": "Hub", "0a": "Dados", "0e": "Vídeo", "e0": "Sem fio (Bluetooth)",
               "ef": "Diversos", "ff": "Específica do fabricante"}


def usb(_):
    out = []
    for d in sorted(glob.glob("/sys/bus/usb/devices/*")):
        base = os.path.basename(d)
        if ":" in base:
            continue
        vid, pid = rd(f"{d}/idVendor"), rd(f"{d}/idProduct")
        if not vid:
            continue
        db = usb_ids().get(vid.lower(), ("", {}))
        vendor = rd(f"{d}/manufacturer") or db[0]
        prod = rd(f"{d}/product") or db[1].get(pid.lower(), "")
        ifaces = []
        drivers = []
        for i in sorted(glob.glob(f"{d}/{base}:*")):
            ic = rd(f"{i}/bInterfaceClass").lower()
            dn = link_name(os.path.join(i, "driver"))
            ifaces.append(f"{os.path.basename(i)}: {_(USB_CLASSES.get(ic, ic))} → {dn or _('sem driver')}")
            if dn and dn not in drivers:
                drivers.append(dn)
        speed = rd(f"{d}/speed")
        det = [(_("Barramento"), base), (_("Velocidade"), f"{speed} Mbit/s" if speed else "?"),
               (_("Consumo máximo"), rd(f"{d}/bMaxPower") or "?")]
        det += [(_("Interface"), x) for x in ifaces]
        serial = rd(f"{d}/serial")
        if serial and not base.startswith("usb"):
            det.append((_("Número de série"), serial))
        unbound = [x for x in ifaces if x.endswith(_("sem driver"))]
        root_hub = base.startswith("usb")
        out.append(Dev("usb", prod or (_("Hub raiz USB") if root_hub else f"{vid}:{pid}"),
                       vendor=vendor, model=prod, hwid=f"USB\\VID_{vid.upper()}&PID_{pid.upper()}",
                       driver=", ".join(drivers) or driver_of(d) or "usb",
                       state=_("Conectado"), problem=(_("Uma ou mais interfaces estão sem driver.")
                                                     if unbound and not root_hub else ""),
                       details=det, path=os.path.realpath(d)))
    return out


def rfkill_state(kind):
    for r in glob.glob("/sys/class/rfkill/rfkill*"):
        if rd(f"{r}/type") == kind:
            return rd(f"{r}/soft") == "1", rd(f"{r}/hard") == "1"
    return None


def bluetooth(_):
    out = []
    rf = rfkill_state("bluetooth")
    for h in sorted(glob.glob("/sys/class/bluetooth/hci[0-9]*")):
        dev = os.path.join(h, "device")
        drv = driver_of(dev)
        det = [(_("Controlador"), os.path.basename(h))]
        comp = dt_compatible(dev)
        if comp:
            det.append((_("Compatível (device tree)"), comp))
        problem = ""
        state = _("Pronto")
        if rf and rf[1]:
            state, problem = _("Bloqueado"), _("Desligado por chave de hardware (rfkill).")
        elif rf and rf[0]:
            state = _("Desligado (rfkill)")
        out.append(Dev("bluetooth", _("Bluetooth integrado") if "uart" in (drv + comp) or "serdev" in dev else
                       os.path.basename(h), vendor="Broadcom/Cypress" if "brcm" in comp or "bcm" in drv else "",
                       model=comp or drv, hwid=comp or os.path.basename(h), driver=drv or module_of(dev) or "?",
                       state=state, problem=problem, details=det, path=os.path.realpath(h)))
    if not out:
        out.append(Dev("bluetooth", _("Nenhum adaptador Bluetooth"), state=_("Não encontrado"), driver="—",
                       problem=_("O controlador Bluetooth não foi registrado pelo kernel.")))
    return out


def network(_):
    out = []
    for n in sorted(glob.glob("/sys/class/net/*")):
        name = os.path.basename(n)
        if name == "lo" or not os.path.exists(f"{n}/device"):
            continue
        wifi = os.path.exists(f"{n}/wireless") or os.path.exists(f"{n}/phy80211")
        dev = os.path.join(n, "device")
        drv = driver_of(dev)
        vid = rd(f"{dev}/../idVendor") or rd(f"{dev}/idVendor")
        pid = rd(f"{dev}/../idProduct") or rd(f"{dev}/idProduct")
        oper = rd(f"{n}/operstate")
        carrier = rd(f"{n}/carrier")
        speed = rd(f"{n}/speed")
        det = [(_("Interface"), name), (_("Endereço MAC"), rd(f"{n}/address")), (_("Estado do enlace"), oper)]
        if speed and speed.lstrip("-").isdigit() and int(speed) > 0:
            det.append((_("Velocidade"), f"{speed} Mbit/s"))
        if os.path.exists(f"{dev}/vendor") and os.path.exists(f"{dev}/device") and not vid:
            det.append(("SDIO", f"{rd(dev + '/vendor')}:{rd(dev + '/device')}"))
        problem = ""
        if wifi:
            rf = rfkill_state("wlan")
            if rf and rf[1]:
                problem = _("Desligado por chave de hardware (rfkill).")
            state = _("Conectado") if oper == "up" else (_("Desligado (rfkill)") if rf and rf[0]
                                                         else _("Não conectado"))
            label = _("Wi-Fi integrado") if drv == "brcmfmac" and not vid else _("Adaptador Wi-Fi")
        else:
            state = _("Cabo conectado") if carrier == "1" else _("Sem cabo")
            label = _("Ethernet integrada") if drv in ("lan78xx", "bcmgenet", "smsc95xx") else _("Adaptador Ethernet")
        hw = f"USB\\VID_{vid.upper()}&PID_{pid.upper()}" if vid else (dt_compatible(dev) or drv)
        vendor = usb_vendor_name(vid) if vid else ("Broadcom/Cypress" if drv == "brcmfmac" else
                                                   ("Microchip" if drv in ("lan78xx", "smsc95xx") else
                                                    ("Broadcom" if drv == "bcmgenet" else "")))
        out.append(Dev("wifi" if wifi else "ethernet", label, vendor=vendor, model=drv, hwid=hw,
                       driver=drv or module_of(dev) or "?", state=state, problem=problem, details=det,
                       path=os.path.realpath(n)))
    for cat, title in (("wifi", _("Nenhum adaptador Wi-Fi")), ("ethernet", _("Nenhum adaptador Ethernet"))):
        if not any(d.cat == cat for d in out):
            out.append(Dev(cat, title, state=_("Não encontrado"), driver="—"))
    return out


def storage(_):
    out = []
    for b in sorted(glob.glob("/sys/block/*")):
        name = os.path.basename(b)
        if name.startswith(("loop", "ram", "zram", "dm-", "md")) or not os.path.exists(f"{b}/device"):
            continue
        dev = os.path.join(b, "device")
        size = int(rd(f"{b}/size") or 0) * 512
        ro = rd(f"{b}/ro") == "1"
        rem = rd(f"{b}/removable") == "1"
        det = [(_("Dispositivo"), "/dev/" + name), (_("Capacidade"), human_bytes(size)),
               (_("Removível"), _("sim") if rem else _("não")), (_("Somente leitura"), _("sim") if ro else _("não"))]
        parts = sorted(os.path.basename(p) for p in glob.glob(f"{b}/{name}*"))
        if parts:
            det.append((_("Partições"), ", ".join(parts)))
        if name.startswith("mmcblk"):
            kind = rd(f"{dev}/type")
            vendor = {"0x000003": "SanDisk", "0x00001b": "Samsung", "0x000002": "Kingston/Toshiba",
                      "0x000027": "Phison", "0x000074": "Transcend", "0x00009f": "Kingston"}.get(
                rd(f"{dev}/manfid"), rd(f"{dev}/manfid"))
            model = rd(f"{dev}/name")
            hw = f"MMC manfid={rd(dev + '/manfid')} oemid={rd(dev + '/oemid')}"
            det += [(_("Tipo"), kind or "SD"), (_("Data de fabricação"), rd(f"{dev}/date") or "?")]
            label = _("Cartão microSD") if kind == "SD" else (kind or "MMC")
            host = os.path.basename(os.path.dirname(os.path.dirname(os.path.realpath(dev))))
            drv = "mmcblk / " + (driver_of(os.path.join(os.path.realpath(dev), "..", "..")) or host)
        else:
            vendor = rd(f"{dev}/vendor")
            model = rd(f"{dev}/model")
            usbdir = os.path.realpath(dev)
            vid = pid = ""
            for _i in range(8):
                usbdir = os.path.dirname(usbdir)
                if os.path.exists(f"{usbdir}/idVendor"):
                    vid, pid = rd(f"{usbdir}/idVendor"), rd(f"{usbdir}/idProduct")
                    break
            hw = f"USB\\VID_{vid.upper()}&PID_{pid.upper()}" if vid else name
            label = _("Unidade USB") if vid else _("Disco")
            drv = "sd / " + (driver_of(os.path.join(os.path.realpath(dev), "..", "..", "..")) or "scsi")
        out.append(Dev("storage", f"{label} ({human_bytes(size)})", vendor=vendor, model=model, hwid=hw,
                       driver=drv, state=_("Somente leitura") if ro else _("Funcionando"),
                       problem=_("O dispositivo está protegido contra gravação.") if ro else "",
                       details=det, path=os.path.realpath(b)))
    return out


def monitors(_):
    out = []
    for c in sorted(glob.glob("/sys/class/drm/card*-*")):
        conn = os.path.basename(c).split("-", 1)[1]
        status = rd(f"{c}/status")
        if status != "connected":
            continue
        e = edid_info(f"{c}/edid")
        modes = util.read_text(f"{c}/modes").split()
        det = [(_("Conector"), conn), (_("Resolução máxima informada"), modes[0] if modes else "?"),
               (_("Modos disponíveis"), str(len(modes))), (_("Ligado"), rd(f"{c}/enabled") or "?")]
        if e.get("size"):
            det.append((_("Tamanho"), e["size"]))
        if e.get("year"):
            det.append((_("Ano de fabricação"), str(e["year"])))
        if e.get("serial"):
            det.append((_("Número de série"), e["serial"]))
        out.append(Dev("monitor", e.get("name") or _("Monitor em {c}").format(c=conn),
                       vendor=e.get("vendor", ""), model=e.get("name", ""),
                       hwid=f"{e['code']}{e['product']}" if e else conn,
                       driver=driver_of(os.path.join(c, "device")) or "drm", state=_("Conectado"),
                       problem="" if e else _("O monitor não enviou dados de identificação (EDID)."),
                       details=det, path=os.path.realpath(c)))
    if not out:
        out.append(Dev("monitor", _("Nenhum monitor detectado"), state=_("Desconectado"), driver="—"))
    return out


def inputs(_):
    out = []
    block = {}
    for line in util.read_text("/proc/bus/input/devices").splitlines() + [""]:
        if not line.strip():
            if block:
                h = block.get("H", "")
                ev = block.get("EV", "")
                kind = None
                if "kbd" in h and ev in ("120013", "12001f", "100013"):
                    kind = "keyboard"
                elif "mouse" in h:
                    kind = "mouse"
                if kind:
                    name = block.get("N", "").replace('Name="', "").rstrip('"')
                    ids = dict(x.split("=", 1) for x in block.get("I", "").split() if "=" in x)
                    sysfs = "/sys" + block.get("S", "").replace("Sysfs=", "")
                    bus = {"0003": "USB", "0005": "Bluetooth", "0019": _("interno"), "0006": _("virtual")}.get(
                        ids.get("Bus", ""), ids.get("Bus", "?"))
                    det = [(_("Barramento"), bus), (_("Conexão física"), block.get("P", "").replace("Phys=", "")),
                           (_("Manipuladores"), h.replace("Handlers=", ""))]
                    vid, pid = ids.get("Vendor", ""), ids.get("Product", "")
                    out.append(Dev(kind, name, vendor=usb_vendor_name(vid) if bus == "USB" else "",
                                   model=name, hwid=f"{bus}\\VID_{vid.upper()}&PID_{pid.upper()}",
                                   driver=driver_of(os.path.join(sysfs, "device")) or "evdev",
                                   state=_("Funcionando"), details=det, path=sysfs))
            block = {}
            continue
        if len(line) > 2 and line[1] == ":":
            k, v = line[0], line[3:]
            if k == "B" and v.startswith("EV="):
                block["EV"] = v[3:]
            elif k not in block:
                block[k] = v
    for kind, title in (("keyboard", _("Nenhum teclado")), ("mouse", _("Nenhum mouse"))):
        if not any(d.cat == kind for d in out):
            out.append(Dev(kind, title, state=_("Não conectado"), driver="—"))
    return out


def unknown(_):
    """USB interfaces with no driver (a driver missing in this system)."""
    out = []
    for i in sorted(glob.glob("/sys/bus/usb/devices/*:*")):
        if os.path.exists(f"{i}/driver"):
            continue
        parent = os.path.dirname(os.path.realpath(i))
        vid, pid = rd(f"{parent}/idVendor"), rd(f"{parent}/idProduct")
        ic = rd(f"{i}/bInterfaceClass").lower()
        modalias = rd(f"{i}/modalias")
        out.append(Dev("unknown", rd(f"{parent}/product") or f"USB {vid}:{pid}",
                       vendor=usb_vendor_name(vid), model=_(USB_CLASSES.get(ic, ic)),
                       hwid=modalias or f"USB\\VID_{vid}&PID_{pid}", driver=_("nenhum"),
                       state=_("Sem driver"), problem=_("Nenhum driver deste sistema reconhece este dispositivo."),
                       details=[(_("Interface"), os.path.basename(i)), (_("Classe"), _(USB_CLASSES.get(ic, ic)))],
                       path=os.path.realpath(i)))
    return out


CATEGORIES = [("cpu", "Processador (CPU)", "system"), ("ram", "Memória (RAM)", "memory"),
              ("gpu", "Placa gráfica (GPU)", "display"), ("audio", "Áudio", "audio"),
              ("usb", "USB", "usb"), ("bluetooth", "Bluetooth", "bluetooth"), ("wifi", "Wi-Fi", "wifi"),
              ("ethernet", "Ethernet", "ethernet"), ("storage", "Armazenamento", "storage"),
              ("monitor", "Monitores", "display"), ("keyboard", "Teclados", "keyboard"),
              ("mouse", "Mouses e touchpads", "mouse"), ("unknown", "Dispositivos desconhecidos", "about")]


# ------------------------------------------------------------------ window
class DeviceManager(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        s = config.load()
        self._ = Translator(s.get("language")).gettext
        _ = self._
        livetheme.follow()
        self.set_title(_("Gerenciador de dispositivos"))
        self.set_icon_name("pionix-devmgr")
        self.set_default_size(860, 560)
        self.fg = config.palette(s)["fg"]
        self.devs = []
        self.sig = None
        self.pending = None

        paned = Gtk.Paned()
        self.add(paned)
        # label, category icon, index in self.devs (-1 = category), problem
        self.store = Gtk.TreeStore(str, GdkPixbuf.Pixbuf, int, str)
        self.tree = Gtk.TreeView(model=self.store, headers_visible=False)
        col = Gtk.TreeViewColumn()
        ir = Gtk.CellRendererPixbuf()
        col.pack_start(ir, False)
        col.add_attribute(ir, "pixbuf", 1)
        tr = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        col.pack_start(tr, True)
        col.add_attribute(tr, "markup", 0)
        self.tree.append_column(col)
        self.tree.get_selection().connect("changed", lambda *_a: self._show())
        lsc = Gtk.ScrolledWindow()
        lsc.set_size_request(320, -1)
        lsc.add(self.tree)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.pack_start(lsc, True, True, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.get_style_context().add_class("dim-label")
        for m in ("top", "bottom", "start", "end"):
            getattr(self.status, f"set_margin_{m}")(6)
        left.pack_start(self.status, False, False, 0)
        paned.pack1(left, False, False)

        self.grid = Gtk.Grid(column_spacing=16, row_spacing=6)
        for m in ("top", "bottom", "start", "end"):
            getattr(self.grid, f"set_margin_{m}")(16)
        rsc = Gtk.ScrolledWindow()
        rsc.add(self.grid)
        paned.pack2(rsc, True, False)

        self.client = None
        if GUdev is not None:
            try:
                self.client = GUdev.Client(subsystems=UDEV_SUBSYSTEMS)
                self.client.connect("uevent", lambda *_a: self._schedule())
            except Exception:  # noqa: BLE001 - fall back to polling
                self.client = None
        self._poll = GLib.timeout_add_seconds(3 if self.client is None else 30, self._check)
        self.connect("destroy", lambda *_a: GLib.source_remove(self._poll))
        self.show_all()
        self.rebuild()

    def _schedule(self):
        # several uevents arrive per plug: rebuild once they settle
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(600, self._uevent_done)

    def _uevent_done(self):
        self.pending = None
        self.rebuild()
        return False

    def _check(self):
        devs = scan(self._)
        if [d.key() for d in devs] != self.sig:
            self.rebuild(devs)
        return True

    def rebuild(self, devs=None):
        _ = self._
        sel = self._selected()
        keep = (sel.cat, sel.name, sel.path) if sel else None
        self.devs = devs if devs is not None else scan(_)
        self.sig = [d.key() for d in self.devs]
        self.store.clear()
        problems = 0
        reselect = None
        for cat, title, icon in CATEGORIES:
            items = [(i, d) for i, d in enumerate(self.devs) if d.cat == cat]
            if cat == "unknown" and not items:
                continue
            bad = sum(1 for _i, d in items if d.problem)
            problems += bad
            label = GLib.markup_escape_text(_(title))
            if bad:
                label += f"  <span foreground='#F59E0B'>⚠ {bad}</span>"
            parent = self.store.append(None, [f"<b>{label}</b>", icons.ui_pixbuf(icon, 18, self.fg), -1, ""])
            for i, d in items:
                text = GLib.markup_escape_text(d.name)
                if d.problem:
                    text = "⚠ " + text
                it = self.store.append(parent, [text, None, i, d.problem])
                if keep and (d.cat, d.name, d.path) == keep:
                    reselect = it
        self.tree.expand_all()
        log = os.environ.get("PIONIX_DEVMGR_LOG")
        if log:  # test hook: one line per refresh
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"rebuild n={len(self.devs)} problems={problems}\n")
        self.status.set_text(_("{n} dispositivos · {p} com aviso · atualização automática {m}").format(
            n=len(self.devs), p=problems, m=_("(udev)") if self.client else _("(a cada 3 s)")))
        if reselect is not None:
            self.tree.get_selection().select_iter(reselect)
        else:
            self._show()

    def _selected(self):
        model, it = self.tree.get_selection().get_selected()
        if it is None:
            return None
        i = model[it][2]
        return self.devs[i] if 0 <= i < len(self.devs) else None

    def _show(self):
        _ = self._
        for c in self.grid.get_children():
            self.grid.remove(c)
        d = self._selected()
        if d is None:
            lab = Gtk.Label(label=_("Escolha um dispositivo para ver os detalhes."), xalign=0)
            lab.get_style_context().add_class("dim-label")
            self.grid.attach(lab, 0, 0, 2, 1)
            self.grid.show_all()
            return
        title = Gtk.Label(xalign=0, wrap=True, selectable=True)
        title.set_markup(f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(d.name)}</span>")
        self.grid.attach(title, 0, 0, 2, 1)
        rows = [(_("Fabricante"), d.vendor or _("não informado")), (_("Modelo"), d.model or _("não informado")),
                (_("ID de hardware"), d.hwid or "—"), (_("Driver"), d.driver or "—"),
                (_("Estado"), d.state or "—"),
                (_("Erros e diagnóstico"), d.problem or _("Nenhum problema detectado."))]
        rows += d.details
        if d.path:
            rows.append((_("Caminho no sistema"), d.path))
        for n, (k, v) in enumerate(rows, start=1):
            kl = Gtk.Label(label=k, xalign=1, yalign=0)
            kl.get_style_context().add_class("dim-label")
            vl = Gtk.Label(label=str(v), xalign=0, selectable=True, wrap=True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            if k == _("Erros e diagnóstico") and d.problem:
                vl.set_markup(f"<span foreground='#F59E0B'>{GLib.markup_escape_text(d.problem)}</span>")
            self.grid.attach(kl, 0, n, 1, 1)
            self.grid.attach(vl, 1, n, 1, 1)
        self.grid.show_all()


class DeviceManagerApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pionix.DeviceManager")

    def do_activate(self):
        w = self.get_active_window() or DeviceManager(self)
        w.present()


def dump(lang="pt_BR"):
    """Text report of every device (pionix-devmgr --list): used by the tests
    and useful over SSH."""
    _ = Translator(lang).gettext
    for cat, title, _icon in CATEGORIES:
        items = [d for d in scan(_) if d.cat == cat]
        if not items:
            continue
        print(f"== {_(title)}")
        for d in items:
            print(f"  {d.name} | {d.vendor or '-'} | {d.hwid or '-'} | driver={d.driver or '-'} | {d.state}"
                  + (f" | PROBLEM: {d.problem}" if d.problem else ""))


def main():
    if "--list" in sys.argv:
        dump(config.load().get("language") or "pt_BR")
        return 0
    GLib.set_prgname("org.pionix.DeviceManager")
    return DeviceManagerApp().run([sys.argv[0]])
