# SPDX-License-Identifier: MIT
"""Pionix Gerenciador de tarefas: processes, CPU, memory, zram, GPU,
temperature, storage and network activity.

Every value is read from the kernel (/proc, /sys) at each refresh; nothing is
estimated or simulated. What a board cannot measure is shown as such (for
example GPU load on the Raspberry Pi 3, whose VideoCore IV driver has no load
counters).

Memory per process = private memory in RAM (RssAnon + RssShmem from
/proc/PID/status) plus, separately, what is in the compressed swap (VmSwap).
CPU % = share of the whole processor (all cores = 100 %), as other systems
show it.
"""

import glob
import os
import pwd
import signal
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import apps as appmod, config, livetheme, sysinfo, util  # noqa: E402
from .i18n import Translator  # noqa: E402

REFRESH_S = 2
HISTORY = 60
# ending these takes the desktop (or the system) down: the button is disabled
PROTECTED = {"init", "labwc", "pionix-shell", "seatd", "dbus-daemon", "udevd", "iwd", "getty",
             "login", "pionix-session", "dbus-run-sessio", "pionix-memguard", "syslogd", "klogd",
             "pulseaudio", "sshd", "pionix-idle", "pionix-toplevel"}
PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
CLK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def rate(n):
    return human(n) + "/s"


# ------------------------------------------------------------------ readers
def read_status(pid):
    d = {}
    for line in util.read_text(f"/proc/{pid}/status").splitlines():
        k, _sep, v = line.partition(":")
        d[k] = v.strip()
    return d


def kb(v):
    try:
        return int(v.split()[0]) * 1024
    except (ValueError, IndexError, AttributeError):
        return 0


def app_index(lang):
    """Executable basename -> (app name, icon) from the .desktop files."""
    idx = {}
    try:
        for a in appmod.load_apps(lang):
            exe = (a.exec or "").split()
            if not exe:
                continue
            first = os.path.basename(exe[0])
            if first == "foot":
                continue  # terminal-based entries all run "foot"
            idx.setdefault(first, (a.name, a.icon))
    except Exception:  # noqa: BLE001 - the list still works without names
        pass
    return idx


class Sampler:
    """Keeps previous counters to turn them into rates."""

    def __init__(self):
        self.prev_cpu = None
        self.prev_cores = {}
        self.prev_proc = {}
        self.prev_disk = None
        self.prev_net = None
        self.prev_gpu = None
        self.t = None

    # --- whole system
    def cpu_cores(self):
        out = []
        for line in util.read_text("/proc/stat").splitlines():
            if line.startswith("cpu") and line[3:4].isdigit():
                f = line.split()
                vals = [int(v) for v in f[1:]]
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                tot = sum(vals)
                p = self.prev_cores.get(f[0])
                self.prev_cores[f[0]] = (tot, idle)
                if p and tot > p[0]:
                    out.append(100.0 * (1 - (idle - p[1]) / (tot - p[0])))
                else:
                    out.append(0.0)
        return out

    def disk(self, dt):
        """(read B/s, write B/s) of whole disks (SD card, USB drives)."""
        rd = wr = 0
        for line in util.read_text("/proc/diskstats").splitlines():
            f = line.split()
            if len(f) < 10:
                continue
            name = f[2]
            if not os.path.exists(f"/sys/block/{name}/device"):
                continue  # partitions, zram, loop
            rd += int(f[5]) * 512
            wr += int(f[9]) * 512
        prev, self.prev_disk = self.prev_disk, (rd, wr)
        if not prev or not dt:
            return 0.0, 0.0
        return max(0, rd - prev[0]) / dt, max(0, wr - prev[1]) / dt

    def net(self, dt):
        """{iface: (rx B/s, tx B/s)} except loopback."""
        now = {}
        for line in util.read_text("/proc/net/dev").splitlines()[2:]:
            name, _sep, rest = line.partition(":")
            name = name.strip()
            f = rest.split()
            if name == "lo" or len(f) < 9:
                continue
            now[name] = (int(f[0]), int(f[8]))
        prev, self.prev_net = self.prev_net, now
        out = {}
        for k, v in now.items():
            p = (prev or {}).get(k)
            out[k] = ((max(0, v[0] - p[0]) / dt, max(0, v[1] - p[1]) / dt) if p and dt else (0.0, 0.0))
        return out

    def gpu(self, dt):
        """v3d load (Raspberry Pi 4) in %, or None where not measurable.

        The v3d driver exports per-queue job runtimes in gpu_stats
        ('queue timestamp jobs runtime_ns'); load = busy time of the busiest
        queue over the interval."""
        paths = glob.glob("/sys/bus/platform/drivers/v3d/*/gpu_stats")
        if not paths:
            return None
        busy = {}
        for line in util.read_text(paths[0]).splitlines()[1:]:
            f = line.split()
            if len(f) >= 4 and f[3].isdigit():
                busy[f[0]] = int(f[3])
        prev, self.prev_gpu = self.prev_gpu, busy
        if not prev or not dt:
            return 0.0
        best = 0.0
        for q, ns in busy.items():
            if q in prev:
                best = max(best, (ns - prev[q]) / (dt * 1e9) * 100)
        return max(0.0, min(100.0, best))

    # --- processes
    def processes(self, total_ticks_delta, ncores):
        out = []
        seen = {}
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            pid = int(name)
            st = util.read_text(f"/proc/{pid}/stat")
            r = st.rfind(")")
            if r < 0:
                continue
            f = st[r + 2:].split()
            try:
                flags = int(f[6])
                ticks = int(f[11]) + int(f[12])
                ppid = int(f[1])
                start = int(f[19])
            except (ValueError, IndexError):
                continue
            if flags & 0x00200000:  # PF_KTHREAD: kernel thread
                continue
            status = read_status(pid)
            if not status:
                continue
            key = (pid, start)
            seen[key] = ticks
            prev = self.prev_proc.get(key)
            cpu = 0.0
            if prev is not None and total_ticks_delta > 0:
                # total_ticks_delta counts all cores: 100 % = whole processor
                cpu = 100.0 * (ticks - prev) / total_ticks_delta
            try:
                uid = int(status.get("Uid", "0").split()[0])
            except ValueError:
                uid = 0
            cmd = util.read_text(f"/proc/{pid}/cmdline").replace("\0", " ").strip()
            out.append({
                "pid": pid, "ppid": ppid, "comm": status.get("Name", "?"), "uid": uid,
                "cpu": max(0.0, cpu), "mem": kb(status.get("RssAnon")) + kb(status.get("RssShmem")),
                "rss": kb(status.get("VmRSS")), "swap": kb(status.get("VmSwap")),
                "threads": status.get("Threads", "1"), "state": status.get("State", "?"),
                "cmd": cmd,
            })
        self.prev_proc = seen
        return out


def user_name(uid, cache={}):  # noqa: B006 - deliberate memo
    if uid not in cache:
        try:
            cache[uid] = pwd.getpwuid(uid).pw_name
        except KeyError:
            cache[uid] = str(uid)
    return cache[uid]


# ------------------------------------------------------------------ graph
class Graph(Gtk.DrawingArea):
    """Small line chart of the last HISTORY samples (0..100 or 0..max)."""

    def __init__(self, color, height=70, fixed_max=100.0):
        super().__init__()
        self.values = []
        self.color = Gdk.RGBA()
        self.color.parse(color)
        self.fixed_max = fixed_max
        self.set_size_request(220, height)
        self.connect("draw", self._draw)

    def push(self, v):
        self.values.append(v)
        del self.values[:-HISTORY]
        self.queue_draw()

    def _draw(self, w, cr):
        a = w.get_allocation()
        W, H = a.width, a.height
        c = self.color
        cr.set_source_rgba(c.red, c.green, c.blue, 0.08)
        cr.rectangle(0, 0, W, H)
        cr.fill()
        cr.set_source_rgba(c.red, c.green, c.blue, 0.35)
        cr.set_line_width(1)
        cr.rectangle(0.5, 0.5, W - 1, H - 1)
        cr.stroke()
        if len(self.values) < 2:
            return False
        top = self.fixed_max or max(1.0, max(self.values) * 1.2)
        step = W / (HISTORY - 1)
        x0 = W - step * (len(self.values) - 1)
        cr.move_to(x0, H)
        for i, v in enumerate(self.values):
            cr.line_to(x0 + i * step, H - min(1.0, v / top) * (H - 2))
        cr.line_to(W, H)
        cr.close_path()
        cr.set_source_rgba(c.red, c.green, c.blue, 0.25)
        cr.fill_preserve()
        cr.new_path()
        for i, v in enumerate(self.values):
            y = H - min(1.0, v / top) * (H - 2)
            (cr.move_to if i == 0 else cr.line_to)(x0 + i * step, y)
        cr.set_source_rgba(c.red, c.green, c.blue, 0.95)
        cr.set_line_width(1.6)
        cr.stroke()
        return False


# ------------------------------------------------------------------ window
COL_PID, COL_NAME, COL_TYPE, COL_USER, COL_CPU, COL_MEM, COL_SWAP, COL_CPU_TXT, COL_MEM_TXT, \
    COL_SWAP_TXT, COL_CMD, COL_ICON, COL_PROTECTED = range(13)


class TaskManager(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        s = config.load()
        self._ = Translator(s.get("language")).gettext
        _ = self._
        livetheme.follow()
        self.set_title(_("Gerenciador de tarefas"))
        self.set_icon_name("pionix-taskmgr")
        self.set_default_size(820, 560)
        self.sampler = Sampler()
        self.apps = app_index(s.get("language") or "pt_BR")
        self.me = os.getuid()
        self.ncores = os.cpu_count() or 1
        self.rows = {}
        self.pending_kill = {}
        self.t_last = None
        accent = config.palette(s)["accent"]

        nb = Gtk.Notebook()
        self.add(nb)

        # ---- processes page
        pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for m in ("top", "bottom", "start", "end"):
            getattr(pbox, f"set_margin_{m}")(8)
        top = Gtk.Box(spacing=8)
        self.filter = Gtk.ComboBoxText()
        for k, label in (("apps", _("Aplicativos e segundo plano")), ("mine", _("Todos os meus processos")),
                         ("all", _("Todos os processos (incluindo o sistema)"))):
            self.filter.append(k, label)
        self.filter.set_active_id("apps")
        self.filter.connect("changed", lambda *_a: self.refresh(force=True))
        top.pack_start(self.filter, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(_("Procurar processo"))
        self.search.connect("search-changed", lambda *_a: self.refresh(force=True))
        top.pack_start(self.search, True, True, 0)
        self.end_btn = Gtk.Button(label=_("Finalizar tarefa"))
        self.end_btn.get_style_context().add_class("destructive-action")
        self.end_btn.connect("clicked", lambda *_a: self.end_task())
        self.end_btn.set_sensitive(False)
        top.pack_end(self.end_btn, False, False, 0)
        pbox.pack_start(top, False, False, 0)

        self.store = Gtk.ListStore(int, str, str, str, float, float, float, str, str, str, str, str, bool)
        self.store.set_sort_column_id(COL_MEM, Gtk.SortType.DESCENDING)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_search_column(COL_NAME)
        name_col = Gtk.TreeViewColumn(_("Nome"))
        icon_r = Gtk.CellRendererPixbuf()
        name_col.pack_start(icon_r, False)
        name_col.add_attribute(icon_r, "icon-name", COL_ICON)
        name_r = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        name_col.pack_start(name_r, True)
        name_col.add_attribute(name_r, "text", COL_NAME)
        name_col.set_expand(True)
        name_col.set_resizable(True)
        name_col.set_sort_column_id(COL_NAME)
        self.view.append_column(name_col)
        for title, col, sort, xalign in ((_("PID"), COL_PID, COL_PID, 1.0), (_("Tipo"), COL_TYPE, COL_TYPE, 0.0),
                                         (_("Usuário"), COL_USER, COL_USER, 0.0),
                                         (_("CPU"), COL_CPU_TXT, COL_CPU, 1.0),
                                         (_("Memória"), COL_MEM_TXT, COL_MEM, 1.0),
                                         (_("Em zram"), COL_SWAP_TXT, COL_SWAP, 1.0)):
            r = Gtk.CellRendererText(xalign=xalign)
            c = Gtk.TreeViewColumn(title, r, text=col)
            c.set_sort_column_id(sort)
            c.set_resizable(True)
            self.view.append_column(c)
        self.view.set_tooltip_column(COL_CMD)
        self.view.get_selection().connect("changed", lambda *_a: self._selected())
        self.view.connect("key-press-event", self._key)
        sc = Gtk.ScrolledWindow()
        sc.add(self.view)
        pbox.pack_start(sc, True, True, 0)
        self.proc_status = Gtk.Label(xalign=0)
        self.proc_status.get_style_context().add_class("dim-label")
        pbox.pack_start(self.proc_status, False, False, 0)
        nb.append_page(pbox, Gtk.Label(label=_("Processos")))

        # ---- performance page
        grid = Gtk.Grid(column_spacing=18, row_spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(grid, f"set_margin_{m}")(12)
        self.graphs = {}
        self.labels = {}
        cards = (("cpu", _("Processador (CPU)"), accent, 100.0),
                 ("mem", _("Memória (RAM)"), "#8B5CF6", 100.0),
                 ("zram", _("Memória comprimida (zram)"), "#F59E0B", 100.0),
                 ("gpu", _("Placa gráfica (GPU)"), "#10B981", 100.0),
                 ("disk", _("Armazenamento"), "#0EA5E9", 0),
                 ("net", _("Rede"), "#EC4899", 0))
        for i, (key, title, color, mx) in enumerate(cards):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            t = Gtk.Label(xalign=0)
            t.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
            box.pack_start(t, False, False, 0)
            g = Graph(color, fixed_max=mx)
            g.set_hexpand(True)
            box.pack_start(g, False, False, 0)
            lab = Gtk.Label(xalign=0, wrap=True, selectable=True)
            lab.set_line_wrap(True)
            box.pack_start(lab, False, False, 0)
            self.graphs[key] = g
            self.labels[key] = lab
            grid.attach(box, i % 2, i // 2, 1, 1)
        psc = Gtk.ScrolledWindow()
        psc.add(grid)
        nb.append_page(psc, Gtk.Label(label=_("Desempenho")))

        acc = Gtk.AccelGroup()
        self.add_accel_group(acc)
        acc.connect(Gdk.keyval_from_name("f"), Gdk.ModifierType.CONTROL_MASK, 0,
                    lambda *a: self.search.grab_focus() or True)
        self.show_all()
        self.refresh(force=True)
        self._timer = GLib.timeout_add_seconds(REFRESH_S, self._tick)
        self.connect("destroy", lambda *_a: GLib.source_remove(self._timer))

    # --------------------------------------------------------------- refresh
    def _tick(self):
        # minimised / hidden: do not spend CPU on an invisible list
        w = self.get_window()
        if w is not None and (w.get_state() & Gdk.WindowState.ICONIFIED):
            return True
        self.refresh()
        return True

    def _kind(self, p):
        exe = os.path.basename(p["cmd"].split()[0]) if p["cmd"] else p["comm"]
        args = p["cmd"].split()
        cand = [exe, p["comm"]] + ([os.path.basename(args[1])] if len(args) > 1 and exe.startswith("python") else [])
        for c in cand:
            if c in self.apps:
                return "app", self.apps[c][0], self.apps[c][1]
        if p["comm"].startswith("WebKit"):
            label = {"WebKitWebProces": self._("Página web (Pionix Browser)"),
                     "WebKitNetworkPr": self._("Rede do navegador (Pionix Browser)"),
                     "WebKitGPUProces": self._("GPU do navegador (Pionix Browser)")}.get(p["comm"], p["comm"])
            return "bg", label, "pionix-browser"
        if p["uid"] < 1000:
            return "sys", p["comm"], ""
        return "bg", p["comm"], ""

    def refresh(self, force=False):
        _ = self._
        now = time.monotonic()
        dt = (now - self.t_last) if self.t_last else 0
        self.t_last = now
        total_prev = self.sampler.prev_cpu
        total_now = sysinfo.cpu_times()
        self.sampler.prev_cpu = total_now
        tdelta = (total_now[0] - total_prev[0]) if total_prev else 0
        cpu_pct = (100.0 * (1 - (total_now[1] - total_prev[1]) / tdelta)) if tdelta > 0 else 0.0
        procs = self.sampler.processes(tdelta, self.ncores)
        self._fill(procs)
        self._perf(max(0.0, cpu_pct), dt, procs)

    def _fill(self, procs):
        _ = self._
        mode = self.filter.get_active_id()
        q = self.search.get_text().strip().lower()
        kinds = {"app": _("Aplicativo"), "bg": _("Segundo plano"), "sys": _("Sistema")}
        keep = set()
        for p in procs:
            kind, name, icon = self._kind(p)
            if mode == "apps" and (kind == "sys" or p["uid"] != self.me):
                continue
            if mode == "mine" and p["uid"] != self.me:
                continue
            if q and q not in name.lower() and q not in p["cmd"].lower() and q != str(p["pid"]):
                continue
            keep.add(p["pid"])
            prot = p["comm"] in PROTECTED or p["pid"] == 1 or p["pid"] == os.getpid()
            vals = {COL_PID: p["pid"], COL_NAME: name, COL_TYPE: kinds[kind],
                    COL_USER: user_name(p["uid"]), COL_CPU: p["cpu"], COL_MEM: float(p["mem"]),
                    COL_SWAP: float(p["swap"]), COL_CPU_TXT: f"{p['cpu']:.1f} %",
                    COL_MEM_TXT: human(p["mem"]), COL_SWAP_TXT: human(p["swap"]) if p["swap"] else "—",
                    COL_CMD: GLib.markup_escape_text(p["cmd"] or p["comm"]),
                    COL_ICON: icon or "", COL_PROTECTED: prot}
            it = self.rows.get(p["pid"])
            if it is not None and self.store.iter_is_valid(it):
                cols = [c for c in vals if c != COL_PID]
                self.store.set(it, cols, [vals[c] for c in cols])
            else:
                self.rows[p["pid"]] = self.store.append([vals[c] for c in range(13)])
        for pid in list(self.rows):
            if pid not in keep:
                it = self.rows.pop(pid)
                if self.store.iter_is_valid(it):
                    self.store.remove(it)
        self.proc_status.set_text(_("{n} processos mostrados de {t} (sem as tarefas internas do kernel)").format(
            n=len(keep), t=len(procs)))
        self._selected()

    def _perf(self, cpu_pct, dt, procs):
        _ = self._
        L = self.labels
        cores = self.sampler.cpu_cores()
        ci = sysinfo.cpu_info()
        temp = sysinfo.temperature()
        self.graphs["cpu"].push(cpu_pct)
        lines = [_("Uso: {p:.0f} %  ·  {n} núcleos").format(p=cpu_pct, n=ci["cores"])]
        if cores:
            lines.append(_("Por núcleo: ") + "  ".join(f"{c:.0f}%" for c in cores))
        if ci.get("cur_mhz"):
            lines.append(_("Frequência: {c} MHz (máx. {m} MHz)").format(c=ci["cur_mhz"], m=ci.get("max_mhz") or "?"))
        lines.append(_("Temperatura: {t}").format(t=f"{temp:.1f} °C" if temp is not None else _("não disponível")))
        uv = sysinfo.undervoltage()
        if uv:
            lines.append(_("Atenção: tensão baixa detectada pela placa (fonte fraca)"))
        lines.append(_("Processos: {p}").format(p=len(procs)))
        L["cpu"].set_text("\n".join(lines))

        mi = {}
        for line in util.read_text("/proc/meminfo").splitlines():
            f = line.split()
            if len(f) >= 2 and f[1].isdigit():
                mi[f[0].rstrip(":")] = int(f[1]) * 1024
        total, avail = mi.get("MemTotal", 1), mi.get("MemAvailable", 0)
        used = total - avail
        self.graphs["mem"].push(100.0 * used / total)
        L["mem"].set_text("\n".join([
            _("Em uso: {u} de {t} ({p:.0f} %)").format(u=human(used), t=human(total), p=100.0 * used / total),
            _("Disponível: {a}").format(a=human(avail)),
            _("Cache de arquivos: {c}").format(c=human(mi.get("Cached", 0) + mi.get("Buffers", 0))),
            _("Reservada para vídeo/GPU (CMA): {c} livre de {t}").format(
                c=human(mi.get("CmaFree", 0)), t=human(mi.get("CmaTotal", 0))) if mi.get("CmaTotal") else "",
        ]).strip())

        st = util.read_text("/sys/block/zram0/mm_stat").split()
        sw_total, sw_free = mi.get("SwapTotal", 0), mi.get("SwapFree", 0)
        if st and sw_total:
            orig, compr, used_z = int(st[0]), int(st[1]), int(st[2])
            self.graphs["zram"].push(100.0 * (sw_total - sw_free) / sw_total)
            alg = util.read_text("/sys/block/zram0/comp_algorithm")
            alg = alg[alg.find("[") + 1:alg.find("]")] if "[" in alg else alg.strip()
            L["zram"].set_text("\n".join([
                _("Páginas guardadas: {o} (ocupam {c} de RAM)").format(o=human(orig), c=human(used_z)),
                _("Compressão: {r:.1f}× ({a})").format(r=(orig / compr) if compr else 0, a=alg),
                _("Swap usado: {u} de {t}").format(u=human(sw_total - sw_free), t=human(sw_total)),
            ]))
        else:
            self.graphs["zram"].push(0)
            L["zram"].set_text(_("zram desativado") if not sw_total else
                               _("Swap: {u} de {t}").format(u=human(sw_total - sw_free), t=human(sw_total)))

        g = self.sampler.gpu(dt)
        drv = sysinfo_gpu_driver()
        if g is None:
            self.graphs["gpu"].push(0)
            L["gpu"].set_text("\n".join([
                _("Driver: {d}").format(d=drv or _("nenhum (renderização por software)")),
                _("Uso da GPU: não mensurável neste modelo (o driver não informa a carga)"),
            ]))
        else:
            self.graphs["gpu"].push(g)
            L["gpu"].set_text("\n".join([_("Uso 3D (v3d): {p:.0f} %").format(p=g),
                                         _("Driver: {d}").format(d=drv or "v3d")]))

        rd, wr = self.sampler.disk(dt)
        self.graphs["disk"].push((rd + wr) / 1024)
        root = sysinfo.storage("/")
        L["disk"].set_text("\n".join([
            _("Leitura: {r}  ·  Escrita: {w}").format(r=rate(rd), w=rate(wr)),
            _("Sistema (/): {u} usados de {t}").format(u=human(root.get("used", 0)), t=human(root.get("total", 0)))
            if root else "",
        ]).strip())

        nets = self.sampler.net(dt)
        rx = sum(v[0] for v in nets.values())
        tx = sum(v[1] for v in nets.values())
        self.graphs["net"].push((rx + tx) / 1024)
        lines = [_("Recebendo: {r}  ·  Enviando: {t}").format(r=rate(rx), t=rate(tx))]
        for name, (r, t) in sorted(nets.items()):
            state = util.read_first(f"/sys/class/net/{name}/operstate")
            lines.append(f"{name}: ↓ {rate(r)}  ↑ {rate(t)}  ({state or '?'})")
        L["net"].set_text("\n".join(lines))

    # --------------------------------------------------------------- end task
    def _current(self):
        model, it = self.view.get_selection().get_selected()
        if it is None:
            return None
        return model[it][COL_PID], model[it][COL_NAME], model[it][COL_PROTECTED], model[it][COL_USER]

    def _selected(self):
        cur = self._current()
        ok = bool(cur) and not cur[2]
        self.end_btn.set_sensitive(ok)
        if cur and cur[2]:
            self.end_btn.set_tooltip_text(self._("Processo essencial do sistema: não pode ser finalizado aqui."))
        else:
            self.end_btn.set_tooltip_text(None)
        if cur and cur[0] in self.pending_kill:
            self.end_btn.set_label(self._("Forçar finalização"))
        else:
            self.end_btn.set_label(self._("Finalizar tarefa"))

    def _key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Delete:
            self.end_task()
            return True
        return False

    def end_task(self):
        _ = self._
        cur = self._current()
        if not cur or cur[2]:
            return
        pid, name, _prot, _user = cur
        force = pid in self.pending_kill
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            return
        except PermissionError:
            self._msg(_("Sem permissão"), _("“{n}” pertence a outro usuário ou ao sistema. "
                                            "Só o administrador pode finalizá-lo.").format(n=name))
            return
        if force:
            self.pending_kill.pop(pid, None)
        else:
            # a program that ignores the request can be forced after 3 s
            self.pending_kill[pid] = time.monotonic()
            GLib.timeout_add_seconds(3, lambda: self._still_alive(pid) or False)
        self.refresh(force=True)

    def _still_alive(self, pid):
        if not os.path.exists(f"/proc/{pid}"):
            self.pending_kill.pop(pid, None)
        self._selected()

    def _msg(self, title, text):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.OK, text=title)
        d.format_secondary_text(text)
        d.run()
        d.destroy()


def sysinfo_gpu_driver():
    from . import perf  # noqa: PLC0415
    return perf.gpu_driver()


class TaskManagerApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.pionix.TaskManager")

    def do_activate(self):
        w = self.get_active_window() or TaskManager(self)
        w.present()


def dump():
    """Text snapshot (pionix-taskmgr --list): the same readers as the window;
    used by the tests and useful over SSH."""
    smp = Sampler()
    t0 = sysinfo.cpu_times()
    smp.processes(0, 1)
    smp.disk(0)
    smp.net(0)
    smp.gpu(0)
    time.sleep(1.0)
    t1 = sysinfo.cpu_times()
    procs = smp.processes(t1[0] - t0[0], os.cpu_count() or 1)
    cpu = 100.0 * (1 - (t1[1] - t0[1]) / (t1[0] - t0[0])) if t1[0] > t0[0] else 0.0
    m = sysinfo.memory()
    rd_, wr_ = smp.disk(1.0)
    g = smp.gpu(1.0)
    print(f"cpu {cpu:.1f}%  mem_used {human(m['used'])} of {human(m['total'])}  "
          f"swap_used {human(m['swap_total'] - m['swap_free'])} of {human(m['swap_total'])}")
    print(f"gpu {'n/a' if g is None else f'{g:.0f}%'} driver={sysinfo_gpu_driver() or 'none'}  "
          f"temp {sysinfo.temperature()}  disk r={rate(rd_)} w={rate(wr_)}")
    for name, (r, t) in sorted(smp.net(1.0).items()):
        print(f"net {name} rx={rate(r)} tx={rate(t)}")
    print(f"{'PID':>6} {'CPU%':>6} {'MEM':>9} {'ZRAM':>9}  NAME")
    for p in sorted(procs, key=lambda p: -p["mem"])[:25]:
        print(f"{p['pid']:>6} {p['cpu']:>6.1f} {human(p['mem']):>9} {human(p['swap']):>9}  {p['comm']}"
              + ("  [protegido]" if p["comm"] in PROTECTED else ""))
    print(f"processes {len(procs)}")


def main():
    if "--list" in sys.argv:
        dump()
        return 0
    GLib.set_prgname("org.pionix.TaskManager")
    return TaskManagerApp().run([sys.argv[0]])
