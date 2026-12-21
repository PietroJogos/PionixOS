// SPDX-License-Identifier: GPL-2.0-only
/*
 * pionix-anim.c: window animations of the Pionix Desktop for labwc.
 *
 * Copyright (C) 2026 Pionix OS contributors. Written for Pionix OS; added to
 * labwc (GPL-2.0-only) by the Pionix build as a patch.
 *
 * Animations: open, close, minimize, unminimize, maximize/restore.
 *
 * How: when a window appears or disappears, a "snapshot" of its scene tree is
 * made in a separate tree above the windows. The snapshot references the
 * window's existing buffers (client surfaces, title bar, borders, shadows):
 * no pixels are copied, wlroots only keeps the buffers locked until the
 * animation ends. Every 16 ms the snapshot's position, size and opacity are
 * updated; the renderer (GLES2 on the Raspberry Pi GPU, or pixman) draws it.
 * While an open/unminimize animation runs, the real window is hidden and
 * shown at the end, so the client's own tree is never modified.
 *
 * Settings: $XDG_CONFIG_HOME/labwc/pionix-animations (re-read on
 * reconfigure), written by Pionix Settings:
 *   mode=full|lite|off      full: fade + scale, lite: short fades only
 *   speed=1.0               duration multiplier (0.25 .. 3)
 * Optional test log: environment PIONIX_ANIM_LOG=<file>, or a line
 * log=<absolute path> in the configuration file (read on reconfigure too).
 */
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wayland-server-core.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/util/box.h>
#include <wlr/util/log.h>
#include "labwc.h"
#include "output.h"
#include "pionix-anim.h"
#include "session-lock.h"
#include "view.h"

enum anim_kind { ANIM_OPEN, ANIM_CLOSE, ANIM_MINIMIZE, ANIM_UNMINIMIZE, ANIM_MAXIMIZE };
static const char *kind_names[] = { "open", "close", "minimize", "unminimize", "maximize" };

enum anim_mode { MODE_OFF, MODE_LITE, MODE_FULL };

struct leaf {
	struct wlr_scene_node *copy;   /* rect or buffer in the snapshot */
	bool is_rect;
	double x, y, w, h;             /* relative to the window content origin */
	float color[4];                /* rects */
	float opacity;                 /* buffers */
};

struct anim {
	struct wl_list link;
	enum anim_kind kind;
	struct view *view;             /* set while the anim keeps the view hidden */
	struct wl_listener view_tree_destroy;
	bool hides_view;
	struct wlr_scene_tree *root;   /* NULL until the snapshot is built */
	struct leaf *leaves;
	size_t nleaves;
	struct wlr_box from, to;       /* content box (layout coords) */
	float alpha_from, alpha_to;
	double start_ms, dur_ms;
	int build_tries;
	char app_id[64];
	int frames;
};

static struct {
	struct server *server;
	struct wlr_scene_tree *tree;
	struct wl_event_source *timer;
	struct wl_list anims;
	enum anim_mode mode;
	double speed;
	FILE *log;
	bool initialized;
} st;

static double
now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

static void
read_config(void)
{
	st.mode = MODE_FULL;
	st.speed = 1.0;
	char path[512];
	const char *xdg = getenv("XDG_CONFIG_HOME");
	const char *home = getenv("HOME");
	if (xdg && *xdg) {
		snprintf(path, sizeof(path), "%s/labwc/pionix-animations", xdg);
	} else if (home) {
		snprintf(path, sizeof(path), "%s/.config/labwc/pionix-animations", home);
	} else {
		return;
	}
	FILE *f = fopen(path, "r");
	if (!f) {
		return;
	}
	char line[128];
	while (fgets(line, sizeof(line), f)) {
		if (!strncmp(line, "mode=", 5)) {
			if (!strncmp(line + 5, "off", 3)) {
				st.mode = MODE_OFF;
			} else if (!strncmp(line + 5, "lite", 4)) {
				st.mode = MODE_LITE;
			} else {
				st.mode = MODE_FULL;
			}
		} else if (!strncmp(line, "log=/", 5) && !st.log) {
			line[strcspn(line, "\r\n")] = '\0';
			st.log = fopen(line + 4, "a");
		} else if (!strncmp(line, "speed=", 6)) {
			double s = atof(line + 6);
			if (s >= 0.25 && s <= 3.0) {
				st.speed = s;
			}
		}
	}
	fclose(f);
}

static void
anim_log(struct anim *a, const char *what)
{
	if (!st.log) {
		return;
	}
	fprintf(st.log, "%.0f %s %s app_id=%s frames=%d dur=%.0f mode=%s\n", now_ms(),
		what, kind_names[a->kind], a->app_id[0] ? a->app_id : "-",
		a->frames, a->dur_ms, st.mode == MODE_FULL ? "full" : "lite");
	fflush(st.log);
}

/* ---------------------------------------------------------------- snapshot */

static bool
buffer_size(struct wlr_scene_buffer *sb, int *w, int *h)
{
	if (sb->dst_width > 0 && sb->dst_height > 0) {
		*w = sb->dst_width;
		*h = sb->dst_height;
		return true;
	}
	if (!sb->buffer) {
		return false;
	}
	if (!wlr_fbox_empty(&sb->src_box)) {
		*w = (int)sb->src_box.width;
		*h = (int)sb->src_box.height;
	} else {
		*w = sb->buffer->width;
		*h = sb->buffer->height;
	}
	if (sb->transform & WL_OUTPUT_TRANSFORM_90) {
		int t = *w;
		*w = *h;
		*h = t;
	}
	return *w > 0 && *h > 0;
}

static bool
no_input(struct wlr_scene_buffer *buffer, double *sx, double *sy)
{
	return false;
}

static void
collect(struct anim *a, struct wlr_scene_node *node, int ox, int oy, size_t *cap, int *nbuffers)
{
	if (!node->enabled) {
		return;
	}
	int x = ox + node->x, y = oy + node->y;
	if (node->type == WLR_SCENE_NODE_TREE) {
		struct wlr_scene_tree *tree = wlr_scene_tree_from_node(node);
		struct wlr_scene_node *child;
		wl_list_for_each(child, &tree->children, link) {
			collect(a, child, x, y, cap, nbuffers);
		}
		return;
	}
	struct leaf leaf = { 0 };
	leaf.x = x;
	leaf.y = y;
	if (node->type == WLR_SCENE_NODE_RECT) {
		struct wlr_scene_rect *r = wlr_scene_rect_from_node(node);
		if (r->width <= 0 || r->height <= 0 || r->color[3] <= 0.f) {
			return;
		}
		leaf.is_rect = true;
		leaf.w = r->width;
		leaf.h = r->height;
		memcpy(leaf.color, r->color, sizeof(leaf.color));
		struct wlr_scene_rect *copy = wlr_scene_rect_create(a->root, r->width, r->height, r->color);
		if (!copy) {
			return;
		}
		leaf.copy = &copy->node;
	} else if (node->type == WLR_SCENE_NODE_BUFFER) {
		struct wlr_scene_buffer *sb = wlr_scene_buffer_from_node(node);
		int w, h;
		if (!sb->buffer || !buffer_size(sb, &w, &h)) {
			return;
		}
		leaf.w = w;
		leaf.h = h;
		leaf.opacity = sb->opacity;
		struct wlr_scene_buffer *copy = wlr_scene_buffer_create(a->root, sb->buffer);
		if (!copy) {
			return;
		}
		wlr_scene_buffer_set_source_box(copy, &sb->src_box);
		wlr_scene_buffer_set_transform(copy, sb->transform);
		wlr_scene_buffer_set_dest_size(copy, w, h);
		wlr_scene_buffer_set_opacity(copy, sb->opacity);
		wlr_scene_buffer_set_filter_mode(copy, WLR_SCALE_FILTER_BILINEAR);
		copy->point_accepts_input = no_input;
		leaf.copy = &copy->node;
		(*nbuffers)++;
	} else {
		return;
	}
	if (a->nleaves == *cap) {
		*cap = *cap ? *cap * 2 : 32;
		a->leaves = realloc(a->leaves, *cap * sizeof(*a->leaves));
	}
	a->leaves[a->nleaves++] = leaf;
}

/* Copy the view's scene tree; returns the number of buffers referenced. */
static int
build_snapshot(struct anim *a, struct view *view)
{
	a->root = wlr_scene_tree_create(st.tree);
	if (!a->root) {
		return 0;
	}
	size_t cap = 0;
	int nbuffers = 0;
	struct wlr_scene_tree *tree = view->scene_tree;
	struct wlr_scene_node *child;
	/* the root's own enabled flag is ignored: an opening view is hidden */
	wl_list_for_each(child, &tree->children, link) {
		collect(a, child, 0, 0, &cap, &nbuffers);
	}
	wlr_scene_node_raise_to_top(&st.tree->node);
	return nbuffers;
}

static void
destroy_snapshot(struct anim *a)
{
	if (a->root) {
		wlr_scene_node_destroy(&a->root->node);   /* unlocks the buffers */
		a->root = NULL;
	}
	free(a->leaves);
	a->leaves = NULL;
	a->nleaves = 0;
}

/* ---------------------------------------------------------------- driving */

static double
ease_out(double p)
{
	return 1.0 - pow(1.0 - p, 3.0);
}

static double
ease_in_out(double p)
{
	return p < 0.5 ? 4.0 * p * p * p : 1.0 - pow(-2.0 * p + 2.0, 3.0) / 2.0;
}

static void
apply(struct anim *a, double p)
{
	double e = (a->kind == ANIM_OPEN || a->kind == ANIM_UNMINIMIZE) ? ease_out(p) : ease_in_out(p);
	double bx = a->from.x + (a->to.x - a->from.x) * e;
	double by = a->from.y + (a->to.y - a->from.y) * e;
	double bw = a->from.width + (a->to.width - a->from.width) * e;
	double bh = a->from.height + (a->to.height - a->from.height) * e;
	/* scale factors relative to the box the snapshot was taken at */
	const struct wlr_box *ref = (a->kind == ANIM_OPEN || a->kind == ANIM_UNMINIMIZE) ? &a->to : &a->from;
	double sx = ref->width > 0 ? bw / ref->width : 1.0;
	double sy = ref->height > 0 ? bh / ref->height : 1.0;
	float alpha = a->alpha_from + (a->alpha_to - a->alpha_from) * (float)e;
	if (a->kind == ANIM_MAXIMIZE) {
		/* the old picture fades out over the window's new contents */
		alpha = (float)(1.0 - p * p);
	}
	wlr_scene_node_set_position(&a->root->node, (int)lround(bx), (int)lround(by));
	for (size_t i = 0; i < a->nleaves; i++) {
		struct leaf *l = &a->leaves[i];
		int x = (int)lround(l->x * sx), y = (int)lround(l->y * sy);
		int w = (int)lround(l->w * sx), h = (int)lround(l->h * sy);
		if (w < 1) {
			w = 1;
		}
		if (h < 1) {
			h = 1;
		}
		wlr_scene_node_set_position(l->copy, x, y);
		if (l->is_rect) {
			struct wlr_scene_rect *r = wlr_scene_rect_from_node(l->copy);
			float c[4] = { l->color[0] * alpha, l->color[1] * alpha, l->color[2] * alpha,
				l->color[3] * alpha };
			wlr_scene_rect_set_size(r, w, h);
			wlr_scene_rect_set_color(r, c);
		} else {
			struct wlr_scene_buffer *b = wlr_scene_buffer_from_node(l->copy);
			wlr_scene_buffer_set_dest_size(b, w, h);
			wlr_scene_buffer_set_opacity(b, l->opacity * alpha);
		}
	}
}

static void
release_view(struct anim *a, bool restore)
{
	if (!a->view) {
		return;
	}
	if (restore && a->hides_view) {
		struct view *v = a->view;
		/* show the real window again unless it was hidden meanwhile */
		if (v->mapped && !v->minimized) {
			wlr_scene_node_set_enabled(&v->scene_tree->node, true);
		}
	}
	wl_list_remove(&a->view_tree_destroy.link);
	a->view = NULL;
}

static void
finish(struct anim *a, const char *why)
{
	anim_log(a, why);
	release_view(a, true);
	destroy_snapshot(a);
	wl_list_remove(&a->link);
	free(a);
}

static void
handle_view_tree_destroy(struct wl_listener *listener, void *data)
{
	struct anim *a = wl_container_of(listener, a, view_tree_destroy);
	wl_list_remove(&a->view_tree_destroy.link);
	a->view = NULL;
}

static int
tick(void *data)
{
	double t = now_ms();
	struct anim *a, *tmp;
	wl_list_for_each_safe(a, tmp, &st.anims, link) {
		if (!a->root) {
			/* open: the client's first buffer reaches the scene with
			 * the commit that mapped it, just after the map signal */
			if (!a->view) {
				finish(a, "cancelled");
				continue;
			}
			if (build_snapshot(a, a->view) == 0) {
				destroy_snapshot(a);
				if (++a->build_tries > 6) {
					finish(a, "no-content");
				}
				continue;
			}
			a->start_ms = t;
		}
		double p = a->dur_ms > 0 ? (t - a->start_ms) / a->dur_ms : 1.0;
		if (p >= 1.0) {
			finish(a, "done");
			continue;
		}
		apply(a, p < 0 ? 0 : p);
		a->frames++;
	}
	if (!wl_list_empty(&st.anims)) {
		wl_event_source_timer_update(st.timer, 16);
	}
	return 0;
}

static void
schedule(void)
{
	wl_event_source_timer_update(st.timer, 1);
}

/* ---------------------------------------------------------------- geometry */

static struct wlr_box
view_box(struct view *view)
{
	struct wlr_box b = view->current;
	if (wlr_box_empty(&b)) {
		b.width = view->pending.width;
		b.height = view->pending.height;
	}
	int lx, ly;
	if (wlr_scene_node_coords(&view->scene_tree->node, &lx, &ly)) {
		b.x = lx;
		b.y = ly;
	}
	return b;
}

static struct wlr_box
scaled_about_center(struct wlr_box b, double f)
{
	struct wlr_box r;
	r.width = (int)lround(b.width * f);
	r.height = (int)lround(b.height * f);
	r.x = b.x + (b.width - r.width) / 2;
	r.y = b.y + (b.height - r.height) / 2;
	return r;
}

/* A small box on the taskbar edge below (or above) the window. */
static struct wlr_box
taskbar_box(struct view *view, struct wlr_box b)
{
	struct wlr_box r = scaled_about_center(b, 0.18);
	struct output *output = view->output;
	if (!output || !output->wlr_output) {
		r.y = b.y + b.height;
		return r;
	}
	struct wlr_box ob;
	wlr_output_layout_get_box(st.server->output_layout, output->wlr_output, &ob);
	struct wlr_box ua = output_usable_area_in_layout_coords(output);
	bool panel_on_top = !wlr_box_empty(&ua) && ua.y > ob.y;
	r.y = panel_on_top ? ob.y - r.height / 2 : ob.y + ob.height - r.height / 2;
	if (r.x < ob.x) {
		r.x = ob.x;
	}
	if (r.x + r.width > ob.x + ob.width) {
		r.x = ob.x + ob.width - r.width;
	}
	return r;
}

/* ---------------------------------------------------------------- API */

void
pionix_anim_init(struct server *server)
{
	st.server = server;
	wl_list_init(&st.anims);
	st.tree = wlr_scene_tree_create(server->workspace_tree);
	st.timer = wl_event_loop_add_timer(server->wl_event_loop, tick, NULL);
	const char *log = getenv("PIONIX_ANIM_LOG");
	if (log && *log) {
		st.log = fopen(log, "a");
	}
	read_config();
	st.initialized = st.tree && st.timer;
	if (st.log) {
		fprintf(st.log, "%.0f init mode=%s speed=%.2f\n", now_ms(),
			st.mode == MODE_OFF ? "off" : st.mode == MODE_LITE ? "lite" : "full", st.speed);
		fflush(st.log);
	}
}

void
pionix_anim_reconfigure(void)
{
	read_config();
	if (st.log) {
		fprintf(st.log, "%.0f reconfigure mode=%s speed=%.2f\n", now_ms(),
			st.mode == MODE_OFF ? "off" : st.mode == MODE_LITE ? "lite" : "full", st.speed);
		fflush(st.log);
	}
}

void
pionix_anim_finish_all(void)
{
	if (!st.initialized) {
		return;
	}
	struct anim *a, *tmp;
	wl_list_for_each_safe(a, tmp, &st.anims, link) {
		finish(a, "flushed");
	}
}

void
pionix_anim_cancel_view(struct view *view)
{
	if (!st.initialized) {
		return;
	}
	struct anim *a, *tmp;
	wl_list_for_each_safe(a, tmp, &st.anims, link) {
		if (a->view == view) {
			finish(a, "interrupted");
		}
	}
}

static struct anim *
new_anim(enum anim_kind kind, struct view *view, bool hides_view)
{
	struct anim *a = calloc(1, sizeof(*a));
	if (!a) {
		return NULL;
	}
	a->kind = kind;
	a->hides_view = hides_view;
	a->view = view;
	snprintf(a->app_id, sizeof(a->app_id), "%s", view->app_id ? view->app_id : "");
	a->view_tree_destroy.notify = handle_view_tree_destroy;
	wl_signal_add(&view->scene_tree->node.events.destroy, &a->view_tree_destroy);
	double base;
	switch (kind) {
	case ANIM_OPEN:
		base = st.mode == MODE_FULL ? 200 : 130;
		break;
	case ANIM_CLOSE:
		base = st.mode == MODE_FULL ? 170 : 110;
		break;
	case ANIM_MINIMIZE:
	case ANIM_UNMINIMIZE:
		base = st.mode == MODE_FULL ? 240 : 130;
		break;
	default:
		base = 200;
	}
	a->dur_ms = base * st.speed;
	a->start_ms = now_ms();
	wl_list_insert(&st.anims, &a->link);
	return a;
}

static bool
animatable(struct view *view)
{
	if (!st.initialized || st.mode == MODE_OFF || !view || !view->scene_tree) {
		return false;
	}
	if (view->server->session_lock_manager && view->server->session_lock_manager->locked) {
		return false;
	}
	struct wlr_box b = view_box(view);
	return b.width > 0 && b.height > 0;
}

/* Called while the view is still visible, right before it is hidden. */
void
pionix_anim_hide(struct view *view)
{
	if (!animatable(view)) {
		return;
	}
	bool minimize = view->mapped && view->minimized;
	struct anim *a = new_anim(minimize ? ANIM_MINIMIZE : ANIM_CLOSE, view, false);
	if (!a) {
		return;
	}
	struct wlr_box b = view_box(view);
	if (build_snapshot(a, view) == 0) {
		finish(a, "no-content");
		return;
	}
	/* the snapshot outlives the view: do not keep a pointer to it */
	release_view(a, false);
	a->from = b;
	a->alpha_from = 1.0f;
	a->alpha_to = 0.0f;
	if (st.mode == MODE_LITE) {
		a->to = b;
	} else if (minimize) {
		a->to = taskbar_box(view, b);
		a->alpha_to = 0.15f;
	} else {
		a->to = scaled_about_center(b, 0.92);
	}
	apply(a, 0.0);
	schedule();
}

/* Called right after the view became visible (map or unminimize). */
void
pionix_anim_show(struct view *view)
{
	if (!animatable(view)) {
		return;
	}
	bool unminimize = view->been_mapped && view->mapped;
	struct anim *a = new_anim(unminimize ? ANIM_UNMINIMIZE : ANIM_OPEN, view, true);
	if (!a) {
		return;
	}
	struct wlr_box b = view_box(view);
	a->to = b;
	a->alpha_from = 0.0f;
	a->alpha_to = 1.0f;
	if (st.mode == MODE_LITE) {
		a->from = b;
	} else if (unminimize) {
		a->from = taskbar_box(view, b);
		a->alpha_from = 0.15f;
	} else {
		a->from = scaled_about_center(b, 0.92);
	}
	/* hide the real window; the snapshot is built on the next tick */
	wlr_scene_node_set_enabled(&view->scene_tree->node, false);
	schedule();
}

/* Maximize/restore: called before (old box) and after (new box) the change. */
void
pionix_anim_maximize(struct view *view, const struct wlr_box *old_box)
{
	if (!animatable(view) || st.mode != MODE_FULL || !view->scene_tree->node.enabled) {
		return;
	}
	struct wlr_box nb = view->pending;
	if (wlr_box_empty(&nb) || wlr_box_equal(&nb, old_box)) {
		return;
	}
	struct anim *a = new_anim(ANIM_MAXIMIZE, view, false);
	if (!a) {
		return;
	}
	if (build_snapshot(a, view) == 0) {
		finish(a, "no-content");
		return;
	}
	release_view(a, false);
	a->from = *old_box;
	a->to = nb;
	a->alpha_from = 1.0f;
	a->alpha_to = 0.0f;
	apply(a, 0.0);
	schedule();
}

/* Old box for pionix_anim_maximize(): the visible content box. */
struct wlr_box
pionix_anim_view_box(struct view *view)
{
	return view_box(view);
}
