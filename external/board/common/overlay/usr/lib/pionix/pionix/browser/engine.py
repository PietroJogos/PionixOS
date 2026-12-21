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

0.0.4 (YouTube used about 1 GB on a Pi 4): on every board
  - VP8/VP9/AV1 count as "needs a hardware decoder" (the Pi has none), so
    sites such as YouTube send H.264, which the Pi decodes in hardware
    (bcm2835-codec through GStreamer's v4l2h264dec) or, failing that, far more
    cheaply than VP9 in software
  - the media buffer of video streams (MSE) is capped: WebKit otherwise keeps
    minutes of video in memory
  - the JavaScript heap is sized for at most 1 GiB of RAM (JSC_forceRAMSize)
  - every web process has a memory limit (memory-pressure settings)
  - background tabs are unloaded after 20 minutes without use
  - video size: at most 854x480 at 30 fps in the light profile (Pi 3 B+),
    1920x1080 on the Pi 4 (60 fps only with the hardware decoder)
"""

import os

import gi
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402

from . import store  # noqa: E402
from .. import perf  # noqa: E402

VERSION = "0.0.4"

# light profile (RAM <= 1.5 GiB, e.g. Pi 3 B+): YouTube at 360p/480p
LIGHT_RAM_MIB = 1536
CODEC_DEVICE_DRIVERS = ("bcm2835-codec",)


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
    # driver; WebKit's GPU compositing is reserved for the Pi 4 class, and
    # never used without a real GPU driver (it would run on Mesa's software
    # rasterizer)
    return (not low_memory_profile(prefs) and os.path.exists("/dev/dri/renderD128")
            and not perf.software_rendering())


def light_profile():
    return mem_total_mib() <= LIGHT_RAM_MIB


def hw_video_decoder():
    """Name of the V4L2 H.264 decoder device (e.g. /dev/video10) or None."""
    try:
        names = os.listdir("/sys/class/video4linux")
    except OSError:
        return None
    for n in sorted(names):
        try:
            with open(f"/sys/class/video4linux/{n}/name", encoding="ascii", errors="replace") as f:
                name = f.read().strip()
        except OSError:
            continue
        # bcm2835-codec registers decode, encode and ISP nodes; the decoder is
        # "bcm2835-codec-decode"
        if name.startswith(CODEC_DEVICE_DRIVERS) and "decode" in name:
            return f"/dev/{n}"
    return None


def hw_decoding(prefs):
    v = prefs.get("hw_video", "auto")
    if v in ("on", "off"):
        return v == "on" and hw_video_decoder() is not None
    return hw_video_decoder() is not None


def video_limits(prefs):
    """(max width, max height, max fps) offered to sites."""
    q = prefs.get("video_quality", "auto")
    if q == "480":
        return 854, 480, 30
    if q == "720":
        return 1280, 720, 30
    if q == "1080":
        return 1920, 1080, 60 if hw_decoding(prefs) else 30
    if q == "max":
        return 7680, 4320, 60
    if light_profile():
        return 854, 480, 30
    return 1920, 1080, 60 if hw_decoding(prefs) else 30


def prepare_environment(prefs):
    """Process environment read by WebKit's web process and GStreamer; must be
    set before the first web process starts (pionix-browser calls this)."""
    low = low_memory_profile(prefs)
    total = mem_total_mib()
    # Without GPU compositing, WebKit's DMA-BUF renderer only costs memory:
    # measured in QEMU (1 GB, no GPU), the browser's own process (not the
    # page) used 298 MB PSS with it and 127 MB without it, also on
    # about:blank and with a bare WebKitWebView. The older path draws the
    # same pages.
    if not gpu_compositing(prefs):
        os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    # MSE: bytes of buffered media per SourceBuffer (WebKit default: unbounded
    # by type, the page decides; YouTube buffers minutes ahead)
    os.environ.setdefault("MSE_MAX_BUFFER_SIZE", "V:24M,A:4M,T:1M" if light_profile() else
                          ("V:40M,A:6M,T:1M" if low else "V:64M,A:8M,T:1M"))
    # JavaScriptCore sizes its heap from the RAM: never assume more than 1 GiB
    # (512 MiB on the light profile) so garbage is collected earlier
    jsc_mib = 512 if light_profile() else min(total, 1024)
    os.environ.setdefault("JSC_forceRAMSize", str(jsc_mib * 1024 * 1024))
    # hardware H.264 decoder (VideoCore, bcm2835-codec) through GStreamer's
    # v4l2h264dec; with it off GStreamer uses the FFmpeg software decoder
    ranks = os.environ.get("GST_PLUGIN_FEATURE_RANK", "")
    extra = "v4l2h264dec:MAX" if hw_decoding(prefs) else "v4l2h264dec:NONE"
    os.environ["GST_PLUGIN_FEATURE_RANK"] = f"{ranks},{extra}" if ranks else extra


def _memory_settings(low):
    ms = WebKit2.MemoryPressureSettings.new()
    total = mem_total_mib()
    # per web process: three quarters of the RAM on small boards. WebKit ends
    # a page whose footprint (resident + swapped, i.e. also what sits in zram)
    # passes this even when the system still has free RAM: in 1 GB emulator
    # tests a YouTube page was ended with 35 % (400 MB still available) and
    # with 50 % (about 500 MB available). On bigger boards a quarter of the
    # RAM, at most 1 GiB. If the system itself runs out, the kernel's OOM
    # killer ends web pages first (pionix-memguard) and MGLRU's min_ttl_ms
    # makes that happen instead of thrashing.
    limit = max(256, min(int(total * (0.75 if low else 0.25)), 1024))
    ms.set_memory_limit(limit)
    ms.set_conservative_threshold(0.33)
    ms.set_strict_threshold(0.5)
    # a runaway page is ended (the tab shows "reload") instead of pushing the
    # whole system into swap and freezing the desktop
    ms.set_kill_threshold(1.0 if low else 1.25)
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
    if prefs.get("video_codecs", "auto") == "auto":
        # the Raspberry Pi has no hardware decoder for these: report them as
        # unsupported so sites pick H.264 (WebKit checks the GStreamer
        # registry for a hardware decoder before saying "probably")
        try:
            s.set_property("media-content-types-requiring-hardware-support",
                           'video/*; codecs="vp*":video/*; codecs="av01*":video/*; codecs="av1*"')
        except TypeError:
            pass
    s.set_default_font_family("Liberation Sans")
    s.set_serif_font_family("Liberation Serif")
    s.set_sans_serif_font_family("Liberation Sans")
    s.set_monospace_font_family("Liberation Mono")
    s.set_default_charset("utf-8")
    s.set_user_agent_with_application_details("PionixBrowser", VERSION)
    return s


MEDIA_SCRIPT = r"""(() => {
  // Pionix Browser: keep video streams within what this Raspberry Pi can
  // decode smoothly (sizes and frame rates offered by YouTube & co.)
  const MAX_W = %(w)d, MAX_H = %(h)d, MAX_FPS = %(fps)d, BLOCK_HW_ONLY = %(block)s;
  const NEEDS_HW = /^(vp0?8|vp0?9|av0?1)/i;
  // Dolby / DTS: GStreamer's PulseAudio and ALSA sinks list them for HDMI /
  // S/PDIF passthrough, so WebKit reports them as playable, but Pionix sets
  // up no passthrough output: YouTube then picks E-AC-3 5.1 and its player
  // stops after the first bytes (measured with 0.0.4 in QEMU). Sites fall
  // back to AAC / Opus.
  const PASSTHROUGH_ONLY = /^(ac-3|ec-3|ac-4|mhm1|mha1|dts[a-z]?)$/i;
  const tooMuch = (type) => {
    const p = {};
    String(type).split(";").forEach((kv) => {
      const i = kv.indexOf("=");
      if (i > 0) p[kv.slice(0, i).trim().toLowerCase()] = kv.slice(i + 1).trim().replace(/"/g, "");
    });
    const codecs = p.codecs ? p.codecs.split(",").map((c) => c.trim()) : [];
    if (codecs.some((c) => PASSTHROUGH_ONLY.test(c))) return true;
    if (BLOCK_HW_ONLY && codecs.some((c) => NEEDS_HW.test(c))) return true;
    if (p.width && +p.width > MAX_W) return true;
    if (p.height && +p.height > MAX_H) return true;
    if (p.framerate && +p.framerate > MAX_FPS) return true;
    return false;
  };
  if (window.MediaSource && MediaSource.isTypeSupported) {
    const orig = MediaSource.isTypeSupported.bind(MediaSource);
    MediaSource.isTypeSupported = (t) => !tooMuch(t) && orig(t);
  }
  if (window.ManagedMediaSource && ManagedMediaSource.isTypeSupported) {
    const origM = ManagedMediaSource.isTypeSupported.bind(ManagedMediaSource);
    ManagedMediaSource.isTypeSupported = (t) => !tooMuch(t) && origM(t);
  }
  // Media Capabilities API (YouTube asks it about audio channels and codecs)
  const mc = window.navigator && navigator.mediaCapabilities;
  if (mc && mc.decodingInfo) {
    const origD = mc.decodingInfo.bind(mc);
    mc.decodingInfo = (cfg) => {
      const a = cfg && cfg.audio, v = cfg && cfg.video;
      if ((a && a.contentType && tooMuch(a.contentType)) ||
          (v && ((v.contentType && tooMuch(v.contentType)) || v.width > MAX_W || v.height > MAX_H ||
                 v.framerate > MAX_FPS))) {
        return Promise.resolve({ supported: false, smooth: false, powerEfficient: false, configuration: cfg });
      }
      return origD(cfg);
    };
  }
  const cpt = HTMLMediaElement.prototype.canPlayType;
  HTMLMediaElement.prototype.canPlayType = function (t) { return tooMuch(t) ? "" : cpt.call(this, t); };
  // YouTube: ask its player for the matching quality level as well
  if (/(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname)) {
    const level = MAX_H <= 360 ? "medium" : MAX_H <= 480 ? "large" : MAX_H <= 720 ? "hd720" :
                  MAX_H <= 1080 ? "hd1080" : null;
    if (level) {
      const apply = () => {
        const pl = document.getElementById("movie_player");
        if (pl && typeof pl.setPlaybackQualityRange === "function") {
          try { pl.setPlaybackQualityRange("tiny", level); } catch (e) { /* player not ready */ }
        }
      };
      document.addEventListener("yt-navigate-finish", apply);
      document.addEventListener("loadeddata", apply, true);
      setInterval(apply, 5000);
    }
  }
})();
"""


def user_content(prefs):
    """UserContentManager with the media limits script (all pages, all frames)."""
    ucm = WebKit2.UserContentManager()
    w, h, fps = video_limits(prefs)
    block = "true" if prefs.get("video_codecs", "auto") == "auto" else "false"
    src = MEDIA_SCRIPT % {"w": w, "h": h, "fps": fps, "block": block}
    script = WebKit2.UserScript.new(src, WebKit2.UserContentInjectedFrames.ALL_FRAMES,
                                    WebKit2.UserScriptInjectionTime.START, None, None)
    ucm.add_script(script)
    return ucm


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
