/* SPDX-License-Identifier: GPL-2.0-only */
/* pionix-anim.h: window animations of the Pionix Desktop (see pionix-anim.c) */
#ifndef LABWC_PIONIX_ANIM_H
#define LABWC_PIONIX_ANIM_H

#include <wlr/util/box.h>

struct server;
struct view;

void pionix_anim_init(struct server *server);
void pionix_anim_reconfigure(void);
void pionix_anim_finish_all(void);
void pionix_anim_cancel_view(struct view *view);
void pionix_anim_hide(struct view *view);
void pionix_anim_show(struct view *view);
void pionix_anim_maximize(struct view *view, const struct wlr_box *old_box);
struct wlr_box pionix_anim_view_box(struct view *view);

#endif /* LABWC_PIONIX_ANIM_H */
