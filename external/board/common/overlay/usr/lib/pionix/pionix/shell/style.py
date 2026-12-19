# SPDX-License-Identifier: MIT
"""CSS for the Pionix shell, generated from the theme/accent settings."""

from .. import config


def css(s):
    p = config.palette(s)
    a = p["accent"]
    fg, dim = p["fg"], p["fg_dim"]
    return f"""
* {{ font-family: "DejaVu Sans", sans-serif; }}
window.px-transparent, window.px-transparent > fixed {{ background-color: transparent; }}

/* ---- panel (taskbar) ---- */
.px-panel {{ background-color: {p['panel']}; color: {fg};
  border-top: 1px solid {p['border']}; }}
.px-panel.top {{ border-top: none; border-bottom: 1px solid {p['border']}; }}
.px-panel button {{ background: none; border: none; box-shadow: none; border-radius: 8px;
  color: {fg}; padding: 2px 8px; min-height: 0; min-width: 0; text-shadow: none; }}
.px-panel button:hover {{ background-color: {p['hover']}; }}
.px-panel button:active, .px-panel button.px-open {{ background-color: {p['press']}; }}
.px-panel .px-start {{ padding: 2px 6px; }}
.px-panel .px-search {{ background-color: {p['hover']}; border: 1px solid {p['border']};
  border-radius: 18px; padding: 2px 14px; color: {dim}; }}
.px-panel .px-search:hover {{ border-color: {a}; }}
.px-panel .px-task {{ border-radius: 8px; padding: 2px 10px; border-bottom: 3px solid transparent; }}
.px-panel .px-task.px-active {{ background-color: {p['hover']}; border-bottom-color: {a}; }}
.px-panel .px-task.px-minimized {{ opacity: 0.6; }}
.px-panel .px-clock {{ font-size: 10pt; }}
.px-panel .px-clock .px-date {{ font-size: 8.5pt; color: {dim}; }}
.px-badge {{ background-color: {a}; color: #FFFFFF; border-radius: 9px; font-size: 7.5pt;
  font-weight: bold; padding: 0 5px; min-width: 9px; }}
.px-sep {{ background-color: {p['border']}; min-width: 1px; margin: 8px 4px; }}

/* ---- flyouts (menus, calendar, power) ---- */
.px-flyout {{ background-color: {p['surface']}; color: {fg}; border: 1px solid {p['border']};
  border-radius: 14px; padding: 14px; box-shadow: 0 6px 22px {p['shadow']}; }}
.px-flyout button {{ border-radius: 8px; }}
.px-flyout label.px-title {{ font-size: 13pt; font-weight: bold; }}
.px-flyout label.px-subtitle, .px-dim {{ color: {dim}; }}
.px-flyout label.px-big {{ font-size: 26pt; font-weight: 300; }}
.px-flyout separator {{ background-color: {p['border']}; margin: 8px 0; }}
.px-flyout entry.px-menu-search {{ min-height: 36px; border-radius: 18px; padding: 0 14px;
  font-size: 11pt; background-color: {p['surface2']}; color: {fg}; border: 1px solid {p['border']}; box-shadow: none; }}
.px-flyout entry.px-menu-search:focus {{ border-color: {a}; }}
.px-flyout flowbox flowboxchild {{ border-radius: 10px; padding: 6px; }}
.px-flyout flowbox flowboxchild:hover {{ background-color: {p['hover']}; }}
.px-flyout flowbox flowboxchild:selected, .px-flyout flowbox flowboxchild:focus {{
  background-color: alpha({a}, 0.22); color: {fg}; outline: none; }}
.px-flyout list, .px-flyout list row {{ background-color: transparent; color: {fg}; }}
.px-flyout list row {{ border-radius: 8px; padding: 6px 8px; }}
.px-flyout list row:hover {{ background-color: {p['hover']}; }}
.px-flyout list row:selected {{ background-color: alpha({a}, 0.25); color: {fg}; }}
.px-flyout .px-section {{ font-weight: bold; color: {dim}; font-size: 9pt; margin: 6px 4px; }}
.px-flyout .px-menu-footer {{ border-top: 1px solid {p['border']}; padding-top: 10px; }}
.px-flyout button.px-flat {{ background: none; border: none; box-shadow: none; color: {fg};
  padding: 6px 10px; }}
.px-flyout button.px-flat:hover {{ background-color: {p['hover']}; }}
.px-flyout button.px-item {{ background: none; border: none; box-shadow: none; color: {fg};
  padding: 7px 12px; border-radius: 6px; }}
.px-flyout button.px-item:hover {{ background-color: {a}; color: #FFFFFF; }}
.px-flyout button.px-accent {{ background-image: none; background-color: {a}; color: #FFFFFF;
  border: none; padding: 8px 16px; }}
.px-flyout button.px-power-btn {{ padding: 14px 18px; min-width: 120px; border-radius: 12px; }}
.px-flyout button.px-power-btn:hover {{ background-color: {p['hover']}; }}
.px-flyout button.px-power-btn.px-danger:hover {{ background-color: alpha({p['danger']}, 0.18); }}
.px-flyout calendar {{ background-color: transparent; color: {fg}; border: none; padding: 4px; }}
.px-flyout calendar:selected {{ background-color: {a}; color: #FFFFFF; border-radius: 6px; }}
.px-flyout calendar.header, .px-flyout calendar.button {{ color: {fg}; }}
.px-flyout scale highlight {{ background-color: {a}; }}
.px-flyout scale slider {{ background-color: {a}; border-color: {a}; }}

/* ---- desktop ---- */
.px-desktop-icon {{ border-radius: 10px; padding: 6px 4px; background: transparent; border: 1px solid transparent; }}
.px-desktop-icon:hover {{ background-color: rgba(255,255,255,0.12); }}
.px-desktop-icon.px-selected {{ background-color: alpha({a}, 0.35); border-color: alpha({a}, 0.8); }}
.px-desktop-icon label {{ color: #FFFFFF; text-shadow: 0 1px 2px rgba(0,0,0,0.8); font-size: 9.5pt;
  background-color: rgba(10,14,22,0.42); border-radius: 6px; padding: 1px 6px; }}

/* ---- notifications ---- */
.px-toast {{ background-color: {p['surface']}; color: {fg}; border: 1px solid {p['border']};
  border-left: 4px solid {a}; border-radius: 12px; padding: 10px 12px; margin: 4px;
  box-shadow: 0 4px 14px {p['shadow']}; }}
.px-toast.px-critical {{ border-left-color: {p['danger']}; }}
.px-toast label.px-summary {{ font-weight: bold; }}
.px-toast label.px-body, .px-note label.px-body {{ color: {dim}; }}
.px-toast button, .px-note button {{ background: none; border: none; box-shadow: none; padding: 2px; min-height: 0; min-width: 0; }}
.px-note {{ background-color: {p['surface2']}; border-radius: 10px; padding: 8px 10px; }}
"""
