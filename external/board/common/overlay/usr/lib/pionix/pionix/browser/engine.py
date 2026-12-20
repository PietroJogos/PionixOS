# SPDX-License-Identifier: MIT
"""Pionix Browser: WebKitGTK setup (contexts, settings, memory, privacy).

Engine: WebKitGTK (WebKit2 4.1 API, GTK 3), the open source web engine of
GNOME Web/Epiphany. Pages run in separate WebKitWebProcess processes inside a
bubblewrap + seccomp sandbox; networking (HTTP/2, HTTPS through GnuTLS with the
Mozilla CA list) runs in WebKitNetworkProcess.

Memory profile (decided from the RAM size; "memory_saver" can force it):
  <= 2 GiB (Pi 3 B+, 1 GiB)   tabs share ONE web process, light cache model,
                              no back/forward page cache, GPU compositing off
                              by default, memory-pressure limits, idle tabs
                              unloaded when memory runs low
  >  2 GiB (Pi 4 2/4/8 GiB)   one web process per tab, full cache, GPU
"""

import os

import gi
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402

from . import store  # noqa: E402

VERSION = "0.0.3"


def mem_total_mib():
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return 1024


def mem_available_mib():
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return 1 << 20


def low_memory_profile(prefs):
    m = prefs["memory_saver"]
    if m == "on":
        return True
    if m == "off":
        return False
    return mem_total_mib() <= 2048


def gpu_compositing(prefs):
    a = prefs["acceleration"]
    if a in ("on", "off"):
        return a == "on"
    # auto: the Pi 3's VideoCore IV has little GPU memory (CMA) and an old GL
    # driver; WebKit's GPU compositing is reserved for the Pi 4 class.
    return not low_memory_profile(prefs) and os.path.exists("/dev/dri/renderD128")


def _memory_settings(low):
    ms = WebKit2.MemoryPressureSettings.new()
    total = mem_total_mib()
    # per web process: ~35% of the RAM on small boards, at most 1.5 GiB
    limit = max(256, min(int(total * (0.35 if low else 0.5)), 1536))
    ms.set_memory_limit(limit)
    ms.set_conservative_threshold(0.33)
    ms.set_strict_threshold(0.5)
    # a runaway page is ended (the tab shows "reload") instead of pushing the
    # whole system into swap and freezing the desktop
    ms.set_kill_threshold(1.0 if low else 0.0)
    ms.set_poll_interval(5.0)
    return ms


def make_context(prefs, private=False):
    """Return a configured WebKit2.WebContext (ephemeral for private windows)."""
    low = low_memory_profile(prefs)
    if private:
        mgr = WebKit2.WebsiteDataManager.new_ephemeral()
    else:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        os.makedirs(store.CACHE_DIR, exist_ok=True)
        mgr = WebKit2.WebsiteDataManager(base_data_directory=os.path.join(store.DATA_DIR, "websitedata"),
                                         base_cache_directory=store.CACHE_DIR)
    try:
        WebKit2.WebsiteDataManager.set_memory_pressure_settings(_memory_settings(low))
    except (AttributeError, TypeError):
        pass
    try:
        ctx = WebKit2.WebContext(website_data_manager=mgr, memory_pressure_settings=_memory_settings(low))
    except TypeError:
        ctx = WebKit2.WebContext(website_data_manager=mgr)
    _enable_sandbox(ctx)
    ctx.set_cache_model(WebKit2.CacheModel.DOCUMENT_BROWSER if low else WebKit2.CacheModel.WEB_BROWSER)
    ctx.set_spell_checking_enabled(False)
    langs = ["pt-BR", "pt", "en-US", "en"]
    try:
        ctx.set_preferred_languages(langs)
    except (AttributeError, TypeError):
        pass
    sec = ctx.get_security_manager()
    # not "local": error pages (shown with the failed site's address) must be
    # able to link to pionix:inicio; pionix:continuar is never loaded, it is
    # intercepted in decide-policy and needs a one-time token of the tab
    sec.register_uri_scheme_as_secure("pionix")
    sec.register_uri_scheme_as_cors_enabled("pionix")
    apply_privacy(ctx, prefs, private)
    return ctx


def _enable_sandbox(ctx):
    """Run web content inside bubblewrap (namespaces) + seccomp.

    With the WebKit2 4.1 API the sandbox is opt-in, and it must be switched on
    before the first web process of the context starts. Pages may still open
    local files from the downloads folder and from USB drives (read-only).
    """
    if not hasattr(ctx, "set_sandbox_enabled"):
        return
    ctx.set_sandbox_enabled(True)
    dl = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    for d in (dl, "/media"):
        if d and os.path.isdir(d) and os.path.realpath(d) != os.path.realpath(os.path.expanduser("~")):
            try:
                ctx.add_path_to_sandbox(d, True)
            except (AttributeError, TypeError):
                pass


def sandbox_enabled(ctx):
    try:
        return bool(ctx.get_sandbox_enabled())
    except AttributeError:
        return False


def apply_privacy(ctx, prefs, private=False):
    mgr = ctx.get_website_data_manager()
    cm = mgr.get_cookie_manager()
    policy = {"all": WebKit2.CookieAcceptPolicy.ALWAYS,
              "none": WebKit2.CookieAcceptPolicy.NEVER}.get(prefs["cookies"],
                                                             WebKit2.CookieAcceptPolicy.NO_THIRD_PARTY)
    cm.set_accept_policy(policy)
    if not private:
        cm.set_persistent_storage(os.path.join(store.DATA_DIR, "cookies.sqlite"),
                                  WebKit2.CookiePersistentStorage.SQLITE)
    try:
        mgr.set_itp_enabled(bool(prefs["tracking_prevention"]))
    except AttributeError:
        pass


def make_settings(prefs):
    s = WebKit2.Settings()
    low = low_memory_profile(prefs)
    s.set_enable_javascript(bool(prefs["javascript"]))
    s.set_javascript_can_open_windows_automatically(not prefs["block_popups"])
    s.set_enable_developer_extras(False)
    s.set_enable_page_cache(not low)
    s.set_enable_smooth_scrolling(not low)
    s.set_enable_media(True)
    s.set_enable_mediasource(True)
    s.set_enable_encrypted_media(False)
    s.set_enable_webgl(gpu_compositing(prefs))
    s.set_enable_back_forward_navigation_gestures(True)
    s.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ALWAYS if gpu_compositing(prefs)
                                       else WebKit2.HardwareAccelerationPolicy.NEVER)
    s.set_default_font_family("Liberation Sans")
    s.set_serif_font_family("Liberation Serif")
    s.set_sans_serif_font_family("Liberation Sans")
    s.set_monospace_font_family("Liberation Mono")
    s.set_default_charset("utf-8")
    s.set_user_agent_with_application_details("PionixBrowser", VERSION)
    return s


def clear_data(ctx, what, callback=None):
    """what: set of 'history-cookies' | 'cache' | 'all'."""
    mgr = ctx.get_website_data_manager()
    T = WebKit2.WebsiteDataTypes
    if "all" in what:
        types = T.ALL
    else:
        types = 0
        if "cookies" in what:
            types |= (T.COOKIES | T.LOCAL_STORAGE | T.INDEXEDDB_DATABASES | T.SESSION_STORAGE
                      | T.SERVICE_WORKER_REGISTRATIONS | T.HSTS_CACHE | T.ITP)
        if "cache" in what:
            types |= T.MEMORY_CACHE | T.DISK_CACHE | T.DOM_CACHE

    def done(m, res, *_a):
        try:
            m.clear_finish(res)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"pionix-browser: clear data: {exc}", flush=True)
        if callback:
            callback()
    mgr.clear(types, 0, None, done, None)


def idle(fn, *args):
    GLib.idle_add(lambda: (fn(*args), False)[1])
