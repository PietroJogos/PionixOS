################################################################################
#
# swayidle
#
################################################################################

SWAYIDLE_VERSION = 1.9.1
SWAYIDLE_SITE = $(call github,swaywm,swayidle,v$(SWAYIDLE_VERSION))
SWAYIDLE_LICENSE = MIT
SWAYIDLE_LICENSE_FILES = LICENSE
SWAYIDLE_DEPENDENCIES = host-pkgconf host-wayland wayland wayland-protocols
SWAYIDLE_CONF_OPTS = \
	-Dman-pages=disabled \
	-Dlogind=disabled \
	-Dzsh-completions=false \
	-Dbash-completions=false \
	-Dfish-completions=false

$(eval $(meson-package))
