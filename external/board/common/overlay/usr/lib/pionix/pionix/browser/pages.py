# SPDX-License-Identifier: MIT
"""Pionix Browser: internal pages (start page, error pages), served as HTML.

The start page is served through the internal "pionix:" URI scheme; error
pages replace a failed page with WebKitWebView.load_alternate_html(). All text
is escaped; nothing here loads remote resources."""

import html
import os
from urllib.parse import quote, urlsplit

LOGO = "/usr/share/pionix/logo/pionix-logo.svg"


def _logo_svg():
    try:
        with open(LOGO, encoding="utf-8") as f:
            svg = f.read()
        i = svg.find("<svg")
        return svg[i:] if i >= 0 else ""
    except OSError:
        return ""


def _css(pal):
    return f"""
:root {{ --bg:{pal['bg']}; --surface:{pal['surface']}; --surface2:{pal['surface2']};
  --fg:{pal['fg']}; --dim:{pal['fg_dim']}; --border:{pal['border']}; --accent:{pal['accent']};
  --danger:{pal['danger']}; color-scheme:{'dark' if pal['dark'] else 'light'}; }}
* {{ box-sizing:border-box; }}
html,body {{ margin:0; min-height:100%; background:var(--bg); color:var(--fg);
  font-family:"DejaVu Sans","Liberation Sans",sans-serif; font-size:15px; }}
a {{ color:var(--accent); }}
main {{ max-width:760px; margin:0 auto; padding:56px 24px 40px; }}
.logo {{ display:flex; justify-content:center; margin-bottom:18px; }}
.logo svg {{ width:96px; height:96px; }}
h1 {{ text-align:center; font-weight:600; font-size:26px; margin:0 0 6px; }}
.sub {{ text-align:center; color:var(--dim); margin:0 0 26px; }}
form.search {{ display:flex; gap:8px; margin:0 auto 34px; max-width:620px; }}
form.search input {{ flex:1; font:inherit; padding:12px 16px; border-radius:24px;
  border:1px solid var(--border); background:var(--surface); color:var(--fg); outline:none; }}
form.search input:focus {{ border-color:var(--accent); box-shadow:0 0 0 3px color-mix(in srgb, var(--accent) 30%, transparent); }}
button, .btn {{ font:inherit; padding:10px 18px; border-radius:20px; border:0; cursor:pointer;
  background:var(--accent); color:#fff; text-decoration:none; display:inline-block; }}
.btn.ghost {{ background:var(--surface2); color:var(--fg); }}
h2 {{ font-size:14px; font-weight:600; color:var(--dim); text-transform:uppercase;
  letter-spacing:.06em; margin:26px 0 10px; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:10px; }}
.tile {{ display:block; padding:12px 14px; border-radius:14px; background:var(--surface);
  border:1px solid var(--border); color:var(--fg); text-decoration:none; overflow:hidden; }}
.tile:hover {{ border-color:var(--accent); }}
.tile b {{ display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:600; }}
.tile span {{ display:block; color:var(--dim); font-size:12px; white-space:nowrap; overflow:hidden;
  text-overflow:ellipsis; margin-top:3px; }}
.box {{ background:var(--surface); border:1px solid var(--border); border-radius:18px; padding:28px 30px; }}
.box h1 {{ text-align:left; }}
.icon {{ width:44px; height:44px; margin-bottom:12px; }} .icon svg {{ width:44px; height:44px; display:block; }}
.warn h1, .warn .icon {{ color:var(--danger); }}
code {{ background:var(--surface2); padding:2px 6px; border-radius:6px; word-break:break-all; }}
.actions {{ display:flex; gap:10px; flex-wrap:wrap; margin-top:22px; }}
details {{ margin-top:22px; color:var(--dim); }}
footer {{ text-align:center; color:var(--dim); font-size:12px; margin-top:40px; }}
"""


# Icons drawn inline (stroke = currentColor): emoji or symbol characters would
# need a font the image does not have and would show up as empty boxes.
_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>')
_ICON_WARN = _SVG.format('<path d="M12 3 2.5 20h19z"/><path d="M12 10v4.5"/><circle cx="12" cy="17.3" r=".6" fill="currentColor"/>')
_ICON_LOCK = _SVG.format('<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>'
                         '<path d="M12 14.5v2.5"/>')
_ICON_SAD = _SVG.format('<circle cx="12" cy="12" r="9"/><path d="M8.5 16.5a5 5 0 0 1 7 0"/>'
                        '<circle cx="9" cy="10" r=".6" fill="currentColor"/><circle cx="15" cy="10" r=".6" fill="currentColor"/>')


def _page(pal, title, body, lang="pt-BR"):
    return (f"<!DOCTYPE html><html lang=\"{lang}\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width\"><title>{html.escape(title)}</title>"
            f"<style>{_css(pal)}</style></head><body>{body}</body></html>")


def _host(uri):
    try:
        return urlsplit(uri).hostname or uri
    except ValueError:
        return uri


def start_page(_, pal, engine, bookmarks, top_sites, private=False):
    """engine: (label, search_url_with_{q}, home)."""
    label, url, _home = engine
    action = url.split("?", 1)[0]
    # keep the engine's fixed parameters (language) as hidden fields
    hidden = ""
    if "?" in url:
        for part in url.split("?", 1)[1].split("&"):
            k, _sep, v = part.partition("=")
            if v != "{q}":
                hidden += f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}">'
    qname = next((p.split("=")[0] for p in url.split("?", 1)[-1].split("&") if p.endswith("={q}")), "q")

    def tiles(items):
        out = []
        for it in items:
            u = it.get("uri", "")
            t = it.get("title") or u
            out.append(f'<a class="tile" href="{html.escape(u)}"><b>{html.escape(t)}</b>'
                       f'<span>{html.escape(_host(u))}</span></a>')
        return '<div class="tiles">' + "".join(out) + "</div>"

    sections = ""
    if bookmarks:
        sections += f"<h2>{html.escape(_('Favoritos'))}</h2>" + tiles(bookmarks[:12])
    if top_sites and not private:
        sections += f"<h2>{html.escape(_('Mais visitados'))}</h2>" + tiles(top_sites[:8])
    title = _("Navegação privada") if private else _("Pionix Browser")
    sub = (_("Nada desta janela fica salvo: histórico, cookies e cache são apagados ao fechá-la.")
           if private else _("Navegue com privacidade: rastreadores de terceiros bloqueados e HTTPS sempre que possível."))
    body = (f'<main><div class="logo">{_logo_svg()}</div><h1>{html.escape(title)}</h1>'
            f'<p class="sub">{html.escape(sub)}</p>'
            f'<form class="search" action="{html.escape(action)}" method="get">'
            f'<input name="{html.escape(qname)}" autofocus autocomplete="off" '
            f'placeholder="{html.escape(_("Pesquisar com {e} ou digitar um endereço").format(e=label))}">'
            f'{hidden}<button type="submit">{html.escape(_("Pesquisar"))}</button></form>'
            f'{sections}<footer>Pionix OS · WebKitGTK</footer></main>')
    return _page(pal, title, body)


def error_page(_, pal, uri, message, detail=""):
    body = (f'<main><div class="box"><div class="icon">{_ICON_WARN}</div>'
            f'<h1>{html.escape(_("Não foi possível abrir a página"))}</h1>'
            f'<p>{html.escape(message)}</p><p><code>{html.escape(uri)}</code></p>'
            f'<div class="actions"><a class="btn" href="{html.escape(uri)}">{html.escape(_("Tentar novamente"))}</a></div>'
            + (f'<details><summary>{html.escape(_("Detalhes técnicos"))}</summary><p>{html.escape(detail)}</p></details>'
               if detail else "")
            + "</div></main>")
    return _page(pal, _("Erro"), body)


def tls_page(_, pal, uri, reasons, continue_uri, clock_hint):
    items = "".join(f"<li>{html.escape(r)}</li>" for r in reasons)
    hint = (f'<p><b>{html.escape(_("Verifique a data e a hora do sistema"))}</b>: '
            f'{html.escape(_("o Raspberry Pi não tem relógio com bateria; sem internet a hora pode estar errada e todos os certificados parecem inválidos."))}</p>'
            if clock_hint else "")
    body = (f'<main><div class="box warn"><div class="icon">{_ICON_LOCK}</div>'
            f'<h1>{html.escape(_("Conexão não segura"))}</h1>'
            f'<p>{html.escape(_("O certificado de segurança de {h} não pôde ser validado. Alguém pode estar tentando interceptar seus dados (senhas, mensagens, cartões).").format(h=_host(uri)))}</p>'
            f'<ul>{items}</ul>{hint}'
            f'<div class="actions"><a class="btn" href="pionix:inicio">{html.escape(_("Voltar para a página inicial"))}</a></div>'
            f'<details><summary>{html.escape(_("Avançado"))}</summary>'
            f'<p>{html.escape(_("Continue somente se você confia nesta rede e sabe por que o certificado é inválido (por exemplo, um equipamento da sua casa). A exceção vale até fechar o navegador."))}</p>'
            f'<p><a class="btn ghost" href="{html.escape(continue_uri)}">{html.escape(_("Continuar para {h} (inseguro)").format(h=_host(uri)))}</a></p>'
            f'</details></div></main>')
    return _page(pal, _("Conexão não segura"), body)


def crash_page(_, pal, uri, reason):
    body = (f'<main><div class="box"><div class="icon">{_ICON_SAD}</div>'
            f'<h1>{html.escape(_("A página parou de funcionar"))}</h1>'
            f'<p>{html.escape(reason)}</p><p><code>{html.escape(uri)}</code></p>'
            f'<div class="actions"><a class="btn" href="{html.escape(uri)}">{html.escape(_("Recarregar"))}</a></div>'
            f'</div></main>')
    return _page(pal, _("Página encerrada"), body)


def file_uri(path):
    return "file://" + quote(os.path.abspath(path))
