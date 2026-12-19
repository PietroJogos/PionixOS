################################################################################
#
# gtk-layer-shell (GTK3)
#
################################################################################

GTK_LAYER_SHELL_VERSION = 0.10.1
GTK_LAYER_SHELL_SITE = $(call github,wmww,gtk-layer-shell,v$(GTK_LAYER_SHELL_VERSION))
GTK_LAYER_SHELL_LICENSE = LGPL-3.0+ (library), MIT (protocols, examples), GPL-3.0+ (tests)
GTK_LAYER_SHELL_LICENSE_FILES = LICENSE_LGPL.txt LICENSE_MIT.txt LICENSE_GPL.txt
GTK_LAYER_SHELL_INSTALL_STAGING = YES
GTK_LAYER_SHELL_DEPENDENCIES = host-pkgconf host-wayland libgtk3 wayland wayland-protocols

GTK_LAYER_SHELL_CONF_OPTS = -Dexamples=false -Ddocs=false -Dtests=false -Dvapi=false

ifeq ($(BR2_PACKAGE_GOBJECT_INTROSPECTION),y)
GTK_LAYER_SHELL_DEPENDENCIES += gobject-introspection
GTK_LAYER_SHELL_CONF_OPTS += -Dintrospection=true
else
GTK_LAYER_SHELL_CONF_OPTS += -Dintrospection=false
endif

$(eval $(meson-package))
