################################################################################
#
# pionix-toplevel (part of Pionix OS)
#
################################################################################

PIONIX_TOPLEVEL_VERSION = 0.0.2
PIONIX_TOPLEVEL_SITE = $(BR2_EXTERNAL_PIONIX_PATH)/package/pionix-toplevel/src
PIONIX_TOPLEVEL_SITE_METHOD = local
PIONIX_TOPLEVEL_LICENSE = MIT (pionix-toplevel), HPND-like (wlr protocol XML)
PIONIX_TOPLEVEL_DEPENDENCIES = host-pkgconf host-wayland wayland

define PIONIX_TOPLEVEL_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) \
		CC="$(TARGET_CC)" CFLAGS="$(TARGET_CFLAGS)" LDFLAGS="$(TARGET_LDFLAGS)" \
		PKG_CONFIG="$(PKG_CONFIG_HOST_BINARY)" \
		WAYLAND_SCANNER="$(HOST_DIR)/bin/wayland-scanner"
endef

define PIONIX_TOPLEVEL_INSTALL_TARGET_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D) DESTDIR=$(TARGET_DIR) install
endef

$(eval $(generic-package))
