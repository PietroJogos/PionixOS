#!/bin/bash
# Build docs/design/identity.html: a self-contained preview (inline SVG) of the
# Pionix visual identity (logo, palette, wallpapers, icons).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ART="${ROOT}/external/board/common/overlay/usr/share/pionix"
OUT="${ROOT}/docs/design/identity.html"
uri() { printf 'data:image/svg+xml;base64,%s' "$(base64 -w0 "$1")"; }
img() { printf '<figure><img src="%s" %s><figcaption>%s</figcaption></figure>\n' "$(uri "$1")" "$2" "$3"; }
{
cat <<'H'
<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Pionix OS — Identidade visual 0.0.2</title>
<style>
body{font-family:"DejaVu Sans","Segoe UI",sans-serif;background:#0B1220;color:#E5E7EB;margin:24px}
h1,h2{color:#5EEAD4;font-weight:700} .row{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end}
figure{margin:0;text-align:center;font-size:12px;color:#9CA3AF}
.wp img{width:384px;height:216px;border-radius:10px;box-shadow:0 4px 18px #0008}
.sw{width:110px;height:64px;border-radius:10px;display:flex;align-items:flex-end;padding:6px;box-sizing:border-box;font-size:12px}
.ui{background:#E5E7EB;color:#111827;padding:10px;border-radius:10px} .ui figcaption{color:#374151;font-size:10px}
</style></head><body>
<h1>Pionix OS — Identidade visual (0.0.2 Alpha)</h1>
<p>Arte original do projeto Pionix OS (licença MIT). Conceito “píon”: o <b>P</b> do logotipo é uma haste com uma órbita, núcleo e partícula.</p>
<h2>Logotipo</h2><div class="row">
H
img "${ART}/logo/pionix-logo.svg" 'width="160"' "pionix-logo.svg"
img "${ART}/logo/pionix-wordmark.svg" 'width="475"' "pionix-wordmark.svg"
cat <<'H'
</div><h2>Paleta</h2><div class="row">
<div class="sw" style="background:#14B8A6">Píon #14B8A6</div><div class="sw" style="background:#7C5CFF">Quark #7C5CFF</div>
<div class="sw" style="background:#FFC145;color:#111">Elétron #FFC145</div><div class="sw" style="background:#0B1220;border:1px solid #334">Espaço #0B1220</div>
<div class="sw" style="background:#F5F7FB;color:#111">Névoa #F5F7FB</div></div>
<h2>Papéis de parede</h2><div class="row wp">
H
for w in orbita aurora horizonte grafite; do img "${ART}/wallpapers/${w}.svg" "" "${w}"; done
echo '</div><h2>Ícones de aplicativos</h2><div class="row">'
for f in "${ART}"/icons/apps/*.svg; do img "$f" 'width="48" height="48"' "$(basename "$f" .svg)"; done
echo '</div><h2>Ícones da interface</h2><div class="row ui">'
for f in "${ART}"/icons/ui/*.svg; do img "$f" 'width="24" height="24"' "$(basename "$f" .svg)"; done
echo '</div></body></html>'
} > "${OUT}"
echo "wrote ${OUT}"
