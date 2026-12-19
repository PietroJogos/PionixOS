################################################################################
#
# pionix-xcompose
#
################################################################################

PIONIX_XCOMPOSE_VERSION = 1.8.12
PIONIX_XCOMPOSE_SOURCE = libX11-$(PIONIX_XCOMPOSE_VERSION).tar.xz
PIONIX_XCOMPOSE_SITE = https://xorg.freedesktop.org/archive/individual/lib
PIONIX_XCOMPOSE_LICENSE = MIT
PIONIX_XCOMPOSE_LICENSE_FILES = COPYING

PIONIX_XCOMPOSE_LOCALE_DIR = $(TARGET_DIR)/usr/share/X11/locale

# Only the UTF-8 locales Pionix offers, plus the index files. The *.pre files
# are processed exactly like libX11's cpprules.in (RAWCPP + CPP_SED_MAGIC).
PIONIX_XCOMPOSE_LOCALES = en_US.UTF-8 pt_BR.UTF-8

define PIONIX_XCOMPOSE_PREPROCESS
	cpp -undef -traditional -DWCHAR32=1 < $(1) | \
		LC_CTYPE=C sed -e '/^\#  *[0-9][0-9]*  *.*$$/d' \
		    -e '/^\#line  *[0-9][0-9]*  *.*$$/d' \
		    -e '/^[	 ]*XCOMM$$/s/XCOMM/\#/' \
		    -e '/^[	 ]*XCOMM[^a-zA-Z0-9_]/s/XCOMM/\#/' \
		    -e '/^[	 ]*XHASH/s/XHASH/\#/' \
		    -e 's,X11_LOCALEDATADIR,/usr/share/X11/locale,g' \
		    -e '/\@\@$$/s/\@\@$$/\\/' \
		    -e '/^$$/d' > $(2)
endef

define PIONIX_XCOMPOSE_INSTALL_TARGET_CMDS
	mkdir -p $(PIONIX_XCOMPOSE_LOCALE_DIR)
	for f in compose.dir locale.dir locale.alias; do \
		$(call PIONIX_XCOMPOSE_PREPROCESS,$(@D)/nls/$$f.pre,$(PIONIX_XCOMPOSE_LOCALE_DIR)/$$f) || exit 1; \
	done
	for l in $(PIONIX_XCOMPOSE_LOCALES); do \
		[ -d $(@D)/nls/$$l ] || continue; \
		mkdir -p $(PIONIX_XCOMPOSE_LOCALE_DIR)/$$l; \
		if [ -f $(@D)/nls/$$l/Compose.pre ]; then \
			$(call PIONIX_XCOMPOSE_PREPROCESS,$(@D)/nls/$$l/Compose.pre,$(PIONIX_XCOMPOSE_LOCALE_DIR)/$$l/Compose) || exit 1; \
		fi; \
		for x in XLC_LOCALE XI18N_OBJS; do \
			[ -f $(@D)/nls/$$l/$$x.pre ] && \
				{ $(call PIONIX_XCOMPOSE_PREPROCESS,$(@D)/nls/$$l/$$x.pre,$(PIONIX_XCOMPOSE_LOCALE_DIR)/$$l/$$x) || exit 1; }; \
			true; \
		done; \
	done
	test -s $(PIONIX_XCOMPOSE_LOCALE_DIR)/en_US.UTF-8/Compose
	grep -q 'en_US.UTF-8/Compose' $(PIONIX_XCOMPOSE_LOCALE_DIR)/compose.dir
	grep -q '^include "/usr/share/X11/locale/en_US.UTF-8/Compose"' $(PIONIX_XCOMPOSE_LOCALE_DIR)/pt_BR.UTF-8/Compose
endef

$(eval $(generic-package))
