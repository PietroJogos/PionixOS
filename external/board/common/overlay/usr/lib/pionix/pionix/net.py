# SPDX-License-Identifier: MIT
"""Network status (sysfs/ioctl), Wi-Fi (iwd over D-Bus) and Bluetooth (BlueZ over D-Bus)."""

import fcntl
import os
import socket
import struct

from gi.repository import Gio, GLib

from . import util

SIOCGIFADDR = 0x8915
SIOCGIFNETMASK = 0x891B


# ------------------------------------------------------------------ status
def _ioctl_addr(ifname, req):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        res = fcntl.ioctl(s.fileno(), req, struct.pack("256s", ifname[:15].encode()))
        return socket.inet_ntoa(res[20:24])
    except OSError:
        return None
    finally:
        s.close()


def default_gateway():
    for line in util.read_text("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if len(f) > 3 and f[1] == "00000000" and int(f[3], 16) & 2:
            return f[0], socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
    return None, None


def dns_servers():
    return [l.split()[1] for l in util.read_text("/etc/resolv.conf").splitlines()
            if l.startswith("nameserver") and len(l.split()) > 1]


def interfaces():
    out = []
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        names = []
    for n in names:
        if n == "lo":
            continue
        base = f"/sys/class/net/{n}"
        wifi = os.path.isdir(f"{base}/wireless") or os.path.exists(f"{base}/phy80211")
        oper = util.read_first(f"{base}/operstate")
        carrier = util.read_first(f"{base}/carrier") == "1"
        out.append({
            "name": n,
            "kind": "wifi" if wifi else ("ethernet" if n.startswith(("eth", "en")) else "other"),
            "state": oper,
            "up": oper == "up" or (oper == "unknown" and carrier),
            "carrier": carrier,
            "mac": util.read_first(f"{base}/address"),
            "ipv4": _ioctl_addr(n, SIOCGIFADDR),
            "netmask": _ioctl_addr(n, SIOCGIFNETMASK),
        })
    return out


def summary():
    """('ethernet'|'wifi'|'offline', interface dict or None)."""
    gw_if, _ = default_gateway()
    ifs = interfaces()
    for i in ifs:
        if i["name"] == gw_if and i["ipv4"]:
            return i["kind"] if i["kind"] in ("ethernet", "wifi") else "ethernet", i
    for i in ifs:
        if i["up"] and i["ipv4"]:
            return i["kind"] if i["kind"] in ("ethernet", "wifi") else "ethernet", i
    return "offline", None


# ------------------------------------------------------------------ D-Bus helpers
def system_bus():
    try:
        return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error:
        return None


def _call(bus, dest, path, iface, method, args=None, reply=None, timeout=5000):
    res = bus.call_sync(dest, path, iface, method, args,
                        GLib.VariantType(reply) if reply else None,
                        Gio.DBusCallFlags.NONE, timeout, None)
    return res.unpack() if res is not None else None


def _managed(bus, dest):
    return _call(bus, dest, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects",
                 None, "(a{oa{sa{sv}}})")[0]


def _set_prop(bus, dest, path, iface, prop, value):
    _call(bus, dest, path, "org.freedesktop.DBus.Properties", "Set",
          GLib.Variant("(ssv)", (iface, prop, value)))


def _node(xml):
    return Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]


# ------------------------------------------------------------------ Wi-Fi (iwd)
IWD = "net.connman.iwd"
IWD_AGENT_XML = """<node><interface name="net.connman.iwd.Agent">
<method name="Release"/>
<method name="RequestPassphrase"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="RequestPrivateKeyPassphrase"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="RequestUserNameAndPassword"><arg type="o" direction="in"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<method name="RequestUserPassword"><arg type="o" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
<method name="Cancel"><arg type="s" direction="in"/></method>
</interface></node>"""


class Wifi:
    AGENT_PATH = "/org/pionix/iwd/agent"

    def __init__(self):
        self.bus = system_bus()
        self._passphrase = None
        self._agent_id = None
        self.error = None

    def available(self):
        if not self.bus:
            self.error = "D-Bus"
            return False
        try:
            _managed(self.bus, IWD)
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def _objects(self):
        try:
            return _managed(self.bus, IWD)
        except GLib.Error as exc:
            self.error = exc.message
            return {}

    def devices(self):
        out = []
        for path, ifaces in self._objects().items():
            dev = ifaces.get("net.connman.iwd.Device")
            if dev:
                out.append({"path": path, "name": dev.get("Name", "?"),
                            "powered": bool(dev.get("Powered")),
                            "mode": dev.get("Mode", ""),
                            "station": "net.connman.iwd.Station" in ifaces,
                            "state": ifaces.get("net.connman.iwd.Station", {}).get("State", ""),
                            "scanning": bool(ifaces.get("net.connman.iwd.Station", {}).get("Scanning"))})
        return out

    def set_powered(self, dev_path, on):
        try:
            _set_prop(self.bus, IWD, dev_path, "net.connman.iwd.Device", "Powered", GLib.Variant("b", on))
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def scan(self, dev_path):
        try:
            _call(self.bus, IWD, dev_path, "net.connman.iwd.Station", "Scan")
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def networks(self, dev_path):
        objs = self._objects()
        try:
            ordered = _call(self.bus, IWD, dev_path, "net.connman.iwd.Station",
                            "GetOrderedNetworks", None, "(a(on))")[0]
        except GLib.Error as exc:
            self.error = exc.message
            return []
        known = {p for p, i in objs.items() if "net.connman.iwd.KnownNetwork" in i}
        out = []
        for path, signal in ordered:
            n = objs.get(path, {}).get("net.connman.iwd.Network", {})
            out.append({"path": path, "name": n.get("Name", "?"), "type": n.get("Type", ""),
                        "connected": bool(n.get("Connected")),
                        "known": n.get("KnownNetwork") in known if n.get("KnownNetwork") else False,
                        "signal": signal / 100.0})
        return out

    def _ensure_agent(self):
        if self._agent_id:
            return
        try:
            self._agent_id = self.bus.register_object(self.AGENT_PATH, _node(IWD_AGENT_XML),
                                                      self._agent_call, None, None)
            _call(self.bus, IWD, "/net/connman/iwd", "net.connman.iwd.AgentManager",
                  "RegisterAgent", GLib.Variant("(o)", (self.AGENT_PATH,)))
        except GLib.Error as exc:
            self.error = exc.message

    def _agent_call(self, conn, sender, path, iface, method, params, invocation):
        if method == "RequestPassphrase" and self._passphrase is not None:
            pw, self._passphrase = self._passphrase, None
            invocation.return_value(GLib.Variant("(s)", (pw,)))
        elif method in ("Release", "Cancel"):
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("net.connman.iwd.Agent.Error.Canceled", "canceled")

    def connect(self, net_path, passphrase, callback):
        """Asynchronous; callback(ok: bool, message: str)."""
        self._ensure_agent()
        self._passphrase = passphrase

        def done(bus, res):
            try:
                bus.call_finish(res)
                callback(True, "")
            except GLib.Error as exc:
                callback(False, exc.message)
        self.bus.call(IWD, net_path, "net.connman.iwd.Network", "Connect", None, None,
                      Gio.DBusCallFlags.NONE, 60000, None, done)

    def disconnect(self, dev_path):
        try:
            _call(self.bus, IWD, dev_path, "net.connman.iwd.Station", "Disconnect")
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def forget(self, net_name):
        for path, ifaces in self._objects().items():
            k = ifaces.get("net.connman.iwd.KnownNetwork")
            if k and k.get("Name") == net_name:
                try:
                    _call(self.bus, IWD, path, "net.connman.iwd.KnownNetwork", "Forget")
                    return True
                except GLib.Error as exc:
                    self.error = exc.message
        return False


# ------------------------------------------------------------------ Bluetooth (BlueZ)
BLUEZ = "org.bluez"
BT_AGENT_XML = """<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>"""


class Bluetooth:
    AGENT_PATH = "/org/pionix/bluez/agent"

    def __init__(self):
        self.bus = system_bus()
        self.error = None
        self._agent_id = None
        self.pairing = None  # device path the user asked to pair (auto-confirm only that)

    def _objects(self):
        try:
            return _managed(self.bus, BLUEZ)
        except GLib.Error as exc:
            self.error = exc.message
            return {}

    def available(self):
        return bool(self.bus) and bool(self.adapters())

    def adapters(self):
        out = []
        for path, ifaces in self._objects().items():
            a = ifaces.get("org.bluez.Adapter1")
            if a:
                out.append({"path": path, "name": a.get("Alias") or a.get("Name", "?"),
                            "address": a.get("Address", ""), "powered": bool(a.get("Powered")),
                            "discovering": bool(a.get("Discovering"))})
        return out

    def devices(self):
        out = []
        for path, ifaces in self._objects().items():
            d = ifaces.get("org.bluez.Device1")
            if d:
                out.append({"path": path, "name": d.get("Alias") or d.get("Name") or d.get("Address", "?"),
                            "address": d.get("Address", ""), "paired": bool(d.get("Paired")),
                            "connected": bool(d.get("Connected")), "icon": d.get("Icon", ""),
                            "rssi": d.get("RSSI")})
        out.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
        return out

    def set_powered(self, path, on):
        try:
            _set_prop(self.bus, BLUEZ, path, "org.bluez.Adapter1", "Powered", GLib.Variant("b", on))
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def discovery(self, path, on):
        try:
            _call(self.bus, BLUEZ, path, "org.bluez.Adapter1",
                  "StartDiscovery" if on else "StopDiscovery")
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False

    def _ensure_agent(self):
        if self._agent_id:
            return
        try:
            self._agent_id = self.bus.register_object(self.AGENT_PATH, _node(BT_AGENT_XML),
                                                      self._agent_call, None, None)
            _call(self.bus, BLUEZ, "/org/bluez", "org.bluez.AgentManager1", "RegisterAgent",
                  GLib.Variant("(os)", (self.AGENT_PATH, "NoInputNoOutput")))
        except GLib.Error as exc:
            self.error = exc.message

    def _agent_call(self, conn, sender, path, iface, method, params, invocation):
        if method in ("Release", "Cancel", "DisplayPinCode", "DisplayPasskey"):
            invocation.return_value(None)
        elif method in ("RequestConfirmation", "RequestAuthorization", "AuthorizeService") \
                and self.pairing and params.unpack()[0] == self.pairing:
            invocation.return_value(None)
        else:
            invocation.return_dbus_error("org.bluez.Error.Rejected", "rejected")

    def _async(self, path, iface, method, callback, timeout=60000):
        def done(bus, res):
            try:
                bus.call_finish(res)
                callback(True, "")
            except GLib.Error as exc:
                callback(False, exc.message)
        self.bus.call(BLUEZ, path, iface, method, None, None, Gio.DBusCallFlags.NONE,
                      timeout, None, done)

    def pair_and_connect(self, path, callback):
        self._ensure_agent()
        self.pairing = path

        def paired(ok, msg):
            if not ok and "AlreadyExists" not in msg:
                callback(False, msg)
                return
            try:
                _set_prop(self.bus, BLUEZ, path, "org.bluez.Device1", "Trusted", GLib.Variant("b", True))
            except GLib.Error:
                pass
            self._async(path, "org.bluez.Device1", "Connect", callback)
        self._async(path, "org.bluez.Device1", "Pair", paired)

    def connect(self, path, callback):
        self._async(path, "org.bluez.Device1", "Connect", callback)

    def disconnect(self, path, callback):
        self._async(path, "org.bluez.Device1", "Disconnect", callback)

    def remove(self, adapter_path, dev_path):
        try:
            _call(self.bus, BLUEZ, adapter_path, "org.bluez.Adapter1", "RemoveDevice",
                  GLib.Variant("(o)", (dev_path,)))
            return True
        except GLib.Error as exc:
            self.error = exc.message
            return False
