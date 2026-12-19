# pionix-toplevel - build with: make CC=... PKG_CONFIG=... WAYLAND_SCANNER=...
WAYLAND_SCANNER ?= wayland-scanner
PKG_CONFIG ?= pkg-config
PROTO = wlr-foreign-toplevel-management-unstable-v1
CFLAGS ?= -O2
WL_CFLAGS = $(shell $(PKG_CONFIG) --cflags wayland-client)
WL_LIBS = $(shell $(PKG_CONFIG) --libs wayland-client)

all: pionix-toplevel

$(PROTO)-client-protocol.h: $(PROTO).xml
	$(WAYLAND_SCANNER) client-header $< $@

$(PROTO)-protocol.c: $(PROTO).xml
	$(WAYLAND_SCANNER) private-code $< $@

pionix-toplevel: pionix-toplevel.c $(PROTO)-protocol.c $(PROTO)-client-protocol.h
	$(CC) $(CFLAGS) -std=c11 -Wall -Wextra -I. $(WL_CFLAGS) -o $@ \
		pionix-toplevel.c $(PROTO)-protocol.c $(LDFLAGS) $(WL_LIBS)

install: pionix-toplevel
	install -D -m 0755 pionix-toplevel $(DESTDIR)/usr/libexec/pionix/pionix-toplevel

clean:
	rm -f pionix-toplevel $(PROTO)-client-protocol.h $(PROTO)-protocol.c

.PHONY: all install clean
