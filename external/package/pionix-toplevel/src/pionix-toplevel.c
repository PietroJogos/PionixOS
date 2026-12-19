// SPDX-License-Identifier: MIT
/*
 * pionix-toplevel - window list bridge for the Pionix Desktop taskbar.
 *
 * Connects to the Wayland compositor, follows the open windows through the
 * wlr-foreign-toplevel-management protocol and prints one JSON object per
 * line on stdout:
 *   {"ev":"new","id":1}
 *   {"ev":"title","id":1,"v":"Terminal"}
 *   {"ev":"app_id","id":1,"v":"foot"}
 *   {"ev":"state","id":1,"activated":true,"maximized":false,"minimized":false,"fullscreen":false}
 *   {"ev":"done","id":1}
 *   {"ev":"closed","id":1}
 * Commands are read from stdin, one per line:
 *   activate|minimize|unminimize|maximize|unmaximize|close <id>
 * Exits when stdin is closed or the compositor goes away.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>

#include "wlr-foreign-toplevel-management-unstable-v1-client-protocol.h"

struct toplevel {
	uint32_t id;
	struct zwlr_foreign_toplevel_handle_v1 *handle;
	struct toplevel *next;
};

static struct wl_display *display;
static struct wl_seat *seat;
static struct zwlr_foreign_toplevel_manager_v1 *manager;
static struct toplevel *toplevels;
static uint32_t next_id = 1;
static int running = 1;

static void print_json_string(const char *s)
{
	putchar('"');
	for (const unsigned char *p = (const unsigned char *)(s ? s : ""); *p; p++) {
		switch (*p) {
		case '"': fputs("\\\"", stdout); break;
		case '\\': fputs("\\\\", stdout); break;
		case '\n': fputs("\\n", stdout); break;
		case '\r': fputs("\\r", stdout); break;
		case '\t': fputs("\\t", stdout); break;
		default:
			if (*p < 0x20)
				printf("\\u%04x", *p);
			else
				putchar(*p);
		}
	}
	putchar('"');
}

static struct toplevel *find_by_handle(struct zwlr_foreign_toplevel_handle_v1 *h)
{
	for (struct toplevel *t = toplevels; t; t = t->next)
		if (t->handle == h)
			return t;
	return NULL;
}

static struct toplevel *find_by_id(uint32_t id)
{
	for (struct toplevel *t = toplevels; t; t = t->next)
		if (t->id == id)
			return t;
	return NULL;
}

static void handle_title(void *data, struct zwlr_foreign_toplevel_handle_v1 *h, const char *title)
{
	struct toplevel *t = data;
	(void)h;
	printf("{\"ev\":\"title\",\"id\":%u,\"v\":", t->id);
	print_json_string(title);
	puts("}");
}

static void handle_app_id(void *data, struct zwlr_foreign_toplevel_handle_v1 *h, const char *app_id)
{
	struct toplevel *t = data;
	(void)h;
	printf("{\"ev\":\"app_id\",\"id\":%u,\"v\":", t->id);
	print_json_string(app_id);
	puts("}");
}

static void handle_output_enter(void *data, struct zwlr_foreign_toplevel_handle_v1 *h, struct wl_output *o)
{
	(void)data; (void)h; (void)o;
}

static void handle_output_leave(void *data, struct zwlr_foreign_toplevel_handle_v1 *h, struct wl_output *o)
{
	(void)data; (void)h; (void)o;
}

static void handle_state(void *data, struct zwlr_foreign_toplevel_handle_v1 *h, struct wl_array *state)
{
	struct toplevel *t = data;
	int max = 0, min = 0, act = 0, full = 0;
	uint32_t *s;
	(void)h;
	wl_array_for_each(s, state) {
		switch (*s) {
		case ZWLR_FOREIGN_TOPLEVEL_HANDLE_V1_STATE_MAXIMIZED: max = 1; break;
		case ZWLR_FOREIGN_TOPLEVEL_HANDLE_V1_STATE_MINIMIZED: min = 1; break;
		case ZWLR_FOREIGN_TOPLEVEL_HANDLE_V1_STATE_ACTIVATED: act = 1; break;
		case ZWLR_FOREIGN_TOPLEVEL_HANDLE_V1_STATE_FULLSCREEN: full = 1; break;
		default: break;
		}
	}
	printf("{\"ev\":\"state\",\"id\":%u,\"activated\":%s,\"maximized\":%s,\"minimized\":%s,\"fullscreen\":%s}\n",
	       t->id, act ? "true" : "false", max ? "true" : "false",
	       min ? "true" : "false", full ? "true" : "false");
}

static void handle_done(void *data, struct zwlr_foreign_toplevel_handle_v1 *h)
{
	struct toplevel *t = data;
	(void)h;
	printf("{\"ev\":\"done\",\"id\":%u}\n", t->id);
	fflush(stdout);
}

static void handle_closed(void *data, struct zwlr_foreign_toplevel_handle_v1 *h)
{
	struct toplevel *t = data;
	struct toplevel **pp;
	printf("{\"ev\":\"closed\",\"id\":%u}\n", t->id);
	fflush(stdout);
	for (pp = &toplevels; *pp; pp = &(*pp)->next) {
		if (*pp == t) {
			*pp = t->next;
			break;
		}
	}
	zwlr_foreign_toplevel_handle_v1_destroy(h);
	free(t);
}

static void handle_parent(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
			  struct zwlr_foreign_toplevel_handle_v1 *parent)
{
	struct toplevel *t = data, *p = parent ? find_by_handle(parent) : NULL;
	(void)h;
	printf("{\"ev\":\"parent\",\"id\":%u,\"parent\":%u}\n", t->id, p ? p->id : 0);
}

static const struct zwlr_foreign_toplevel_handle_v1_listener handle_listener = {
	.title = handle_title,
	.app_id = handle_app_id,
	.output_enter = handle_output_enter,
	.output_leave = handle_output_leave,
	.state = handle_state,
	.done = handle_done,
	.closed = handle_closed,
	.parent = handle_parent,
};

static void manager_toplevel(void *data, struct zwlr_foreign_toplevel_manager_v1 *m,
			     struct zwlr_foreign_toplevel_handle_v1 *h)
{
	struct toplevel *t = calloc(1, sizeof(*t));
	(void)data; (void)m;
	if (!t)
		return;
	t->id = next_id++;
	t->handle = h;
	t->next = toplevels;
	toplevels = t;
	zwlr_foreign_toplevel_handle_v1_add_listener(h, &handle_listener, t);
	printf("{\"ev\":\"new\",\"id\":%u}\n", t->id);
}

static void manager_finished(void *data, struct zwlr_foreign_toplevel_manager_v1 *m)
{
	(void)data; (void)m;
	running = 0;
}

static const struct zwlr_foreign_toplevel_manager_v1_listener manager_listener = {
	.toplevel = manager_toplevel,
	.finished = manager_finished,
};

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
			    const char *iface, uint32_t version)
{
	(void)data;
	if (strcmp(iface, zwlr_foreign_toplevel_manager_v1_interface.name) == 0 && !manager) {
		manager = wl_registry_bind(reg, name, &zwlr_foreign_toplevel_manager_v1_interface,
					   version < 3 ? version : 3);
		zwlr_foreign_toplevel_manager_v1_add_listener(manager, &manager_listener, NULL);
	} else if (strcmp(iface, wl_seat_interface.name) == 0 && !seat) {
		seat = wl_registry_bind(reg, name, &wl_seat_interface, 1);
	}
}

static void registry_global_remove(void *data, struct wl_registry *reg, uint32_t name)
{
	(void)data; (void)reg; (void)name;
}

static const struct wl_registry_listener registry_listener = {
	.global = registry_global,
	.global_remove = registry_global_remove,
};

static void run_command(char *line)
{
	char cmd[32];
	unsigned int id;
	struct toplevel *t;

	if (sscanf(line, "%31s %u", cmd, &id) != 2)
		return;
	t = find_by_id(id);
	if (!t)
		return;
	if (strcmp(cmd, "activate") == 0 && seat)
		zwlr_foreign_toplevel_handle_v1_activate(t->handle, seat);
	else if (strcmp(cmd, "minimize") == 0)
		zwlr_foreign_toplevel_handle_v1_set_minimized(t->handle);
	else if (strcmp(cmd, "unminimize") == 0)
		zwlr_foreign_toplevel_handle_v1_unset_minimized(t->handle);
	else if (strcmp(cmd, "maximize") == 0)
		zwlr_foreign_toplevel_handle_v1_set_maximized(t->handle);
	else if (strcmp(cmd, "unmaximize") == 0)
		zwlr_foreign_toplevel_handle_v1_unset_maximized(t->handle);
	else if (strcmp(cmd, "close") == 0)
		zwlr_foreign_toplevel_handle_v1_close(t->handle);
}

int main(void)
{
	static char buf[4096];
	size_t used = 0;

	display = wl_display_connect(NULL);
	if (!display) {
		fprintf(stderr, "pionix-toplevel: cannot connect to the Wayland display\n");
		return 1;
	}
	struct wl_registry *reg = wl_display_get_registry(display);
	wl_registry_add_listener(reg, &registry_listener, NULL);
	wl_display_roundtrip(display);
	if (!manager) {
		fprintf(stderr, "pionix-toplevel: compositor lacks wlr-foreign-toplevel-management\n");
		return 2;
	}
	wl_display_roundtrip(display);
	fflush(stdout);

	while (running) {
		struct pollfd fds[2] = {
			{ .fd = wl_display_get_fd(display), .events = POLLIN },
			{ .fd = STDIN_FILENO, .events = POLLIN },
		};
		while (wl_display_prepare_read(display) != 0)
			wl_display_dispatch_pending(display);
		wl_display_flush(display);
		if (poll(fds, 2, -1) < 0) {
			wl_display_cancel_read(display);
			if (errno == EINTR)
				continue;
			break;
		}
		if (fds[0].revents & POLLIN) {
			if (wl_display_read_events(display) < 0)
				break;
		} else {
			wl_display_cancel_read(display);
		}
		if (fds[0].revents & (POLLERR | POLLHUP))
			break;
		if (wl_display_dispatch_pending(display) < 0)
			break;
		fflush(stdout);

		if (fds[1].revents & (POLLIN | POLLHUP)) {
			ssize_t n = read(STDIN_FILENO, buf + used, sizeof(buf) - 1 - used);
			if (n <= 0)
				break; /* parent went away */
			used += (size_t)n;
			buf[used] = '\0';
			char *start = buf, *nl;
			while ((nl = strchr(start, '\n'))) {
				*nl = '\0';
				run_command(start);
				start = nl + 1;
			}
			used = strlen(start);
			memmove(buf, start, used + 1);
			if (used >= sizeof(buf) - 1)
				used = 0;
			wl_display_flush(display);
		}
	}
	wl_display_disconnect(display);
	return 0;
}
