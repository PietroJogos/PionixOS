################################################################################
#
# labwc (Wayland compositor; 0.9.x series matches wlroots 0.19)
#
################################################################################

LABWC_VERSION = 0.9.8
LABWC_SITE = $(call github,labwc,labwc,$(LABWC_VERSION))
LABWC_LICENSE = GPL-2.0
LABWC_LICENSE_FILES = LICENSE
LABWC_DEPENDENCIES = \
	host-pkgconf host-wayland wlroots wayland wayland-protocols \
	libxkbcommon libdrm libxml2 libglib2 cairo pango libinput pixman libpng

LABWC_CONF_OPTS = \
	-Dxwayland=disabled \
	-Dicon=disabled \
	-Dnls=disabled \
	-Dman-pages=disabled \
	-Dtest=disabled

ifeq ($(BR2_PACKAGE_LIBRSVG),y)
LABWC_DEPENDENCIES += librsvg
LABWC_CONF_OPTS += -Dsvg=enabled
else
LABWC_CONF_OPTS += -Dsvg=disabled
endif

# Pionix window animations (0.0.4): the module itself is kept as plain source
# files next to this makefile; 0001-pionix-window-animations.patch hooks it in.
define LABWC_PIONIX_ANIM_SOURCES
	cp $(LABWC_PKGDIR)/pionix-anim/pionix-anim.c $(@D)/src/
	cp $(LABWC_PKGDIR)/pionix-anim/pionix-anim.h $(@D)/include/
endef
LABWC_POST_PATCH_HOOKS += LABWC_PIONIX_ANIM_SOURCES

$(eval $(meson-package))
