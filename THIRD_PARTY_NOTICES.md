# Avisos de terceiros (Third-party notices)

A imagem do Pionix OS 0.0.4 Alpha é montada a partir dos componentes de código
aberto abaixo e de firmwares binários redistribuíveis da Raspberry Pi e da
Broadcom/Cypress. Cada componente mantém sua licença original. Os arquivos
originais do Pionix OS (código, logotipo, ícones, cursores, papéis de parede)
estão sob a [licença MIT](LICENSE).

O manifesto gerado pelo Buildroot (`./build.sh legal-info`) está em
[legal/manifest.csv](legal/manifest.csv). Ele lista os 123 pacotes da imagem, com
versão, licença e origem. Os textos de licença estão em
[legal/licenses/](legal/licenses/).

## Base do sistema

| Componente | Versão | Licença |
|---|---|---|
| Linux (fork Raspberry Pi) | 6.12.61, commit `21b410140c47` | GPL-2.0 (DTBs: GPL-2.0 / MIT) |
| BusyBox | 1.37.0 | GPL-2.0, bzip2-1.0.4 |
| GNU C Library (toolchain Bootlin 2025.08-1) | 2.41 | LGPL-2.1+ |
| GCC runtime (libgcc, libstdc++) | 14.3.0 | GPL-3.0 com GCC Runtime Library Exception |
| eudev | 3.2.14 | GPL-2.0+ (programas), LGPL-2.1+ (bibliotecas) |
| util-linux | 2.41.4 | GPL-2.0+, BSD-4-Clause, LGPL-2.1+, BSD-3-Clause, BSD-2-Clause, ISC, MIT |
| e2fsprogs | 1.47.3 | GPL-2.0; libss/libet: MIT-like com cláusula de publicidade |
| kbd / kmod / xz | 2.9.0 / 33 / 5.8.3 | GPL-2.0+ / LGPL-2.1+ e GPL-2.0+ / domínio público, 0BSD, GPL, LGPL |
| D-Bus | 1.14.10 | AFL-2.1 ou GPL-2.0+ |
| sudo | 1.9.17p2 | ISC, BSD-3-Clause |
| ncurses / readline / libxcrypt | 6.6 / 8.3 / 4.5.2 | MIT com cláusula de publicidade / GPL-3.0+ / LGPL-2.1+ |
| tzdata | 2026b | domínio público |
| Scripts de init do Buildroot | 2026.02.3 | GPL-2.0 |

## Interface gráfica

| Componente | Versão | Licença |
|---|---|---|
| labwc (compositor) | 0.9.8 | GPL-2.0 |
| wlroots | 0.19.2 | MIT |
| Wayland / wayland-protocols | 1.24.0 / 1.45 | MIT |
| libinput / libevdev / libxkbcommon / xkeyboard-config | 1.31.1 / 1.13.5 / 1.9.2 / 2.38 | MIT |
| libdrm / libdisplay-info / pixman / seatd | 2.4.131 / 0.3.0 / 0.46.4 / 0.9.1 | MIT |
| Mesa 3D (drivers vc4 e v3d) | 26.0.1 | MIT, SGI, Khronos |
| GTK 3 | 3.24.51 | LGPL-2.0+ |
| GLib / GdkPixbuf / Pango / ATK-SPI (at-spi2-core) | 2.86.5 / 2.42.12 / 1.56.4 / 2.58.2 | LGPL-2.1+ / LGPL-2.1+ / LGPL-2.0+ / LGPL-2.1+ |
| cairo / pycairo | 1.18.4 / 1.29.0 | LGPL-2.1 ou MPL-1.1 |
| HarfBuzz / FreeType / fontconfig / FriBidi | 12.3.2 / 2.14.3 / 2.17.1 / 1.0.16 | MIT / FTL ou GPL-2.0+ / licença fontconfig / LGPL-2.1+ |
| librsvg | 2.50.9 | LGPL-2.1+ |
| libepoxy / libpng / zlib / expat / libxml2 / PCRE2 / libffi | — | MIT / Libpng-2.0 / Zlib / MIT / MIT / BSD-3-Clause / MIT |
| gtk-layer-shell | 0.10.1 | LGPL-3.0+ (biblioteca), MIT (protocolos) |
| swayidle / wlr-randr | 1.9.1 / 0.5.0 | MIT |
| foot (terminal) / fcft / tllist | 1.24.0 / 3.3.2 / 1.1.0 | MIT |
| Python | 3.14.5 | Python-2.0 (PSF) e outras indicadas no pacote |
| PyGObject / gobject-introspection | 3.54.5 / 1.84.0 | LGPL-2.1+ / LGPL-2.0+, GPL-2.0+, BSD-2-Clause |
| Fontes DejaVu | 2.37 | licença DejaVu (Bitstream Vera + domínio público) |
| adwaita-icon-theme / hicolor-icon-theme | 3.37.2 / 0.18 | LGPL-3.0 ou CC-BY-SA-3.0 / GPL-2.0 |
| shared-mime-info / hwdata | 1.12 / 0.403 | GPL-2.0 / GPL-2.0+, BSD-3-Clause, XFree86 1.0 |
| Tabelas Compose do X11 (`pionix-xcompose`, só os dados `nls/` do libX11) | libX11 1.8.12 | MIT |

## Pionix Browser (motor web e multimídia)

| Componente | Versão | Licença |
|---|---|---|
| WebKitGTK | 2.52.3 | LGPL-2.1+, BSD-2-Clause |
| libsoup 3 / glib-networking | 3.6.6 / 2.76.0 | LGPL-2.0+ |
| GnuTLS / Nettle / GMP / libtasn1 / libunistring | 3.8.13 / 3.10.2 / 6.3.0 / 4.21.0 / 1.4.2 | LGPL-2.1+ / GPL-2.0+ ou LGPL-3.0+ / LGPL-3.0+ ou GPL-2.0+ / LGPL-2.1+ (biblioteca) / LGPL-3.0+ ou GPL-2.0 |
| p11-kit / libpsl / nghttp2 / brotli | 0.26.2 / 0.21.5 / 1.64.0 / 1.2.0 | BSD-3-Clause / MIT, BSD-3-Clause / MIT / MIT |
| ICU | 78.2 | licença ICU (Unicode) |
| libxslt / SQLite / woff2 / libwebp / libjpeg-turbo / libvpx | 1.1.45 / 3.51.3 / 1.0.2 / 1.6.0 / 3.1.2 / 1.16.0 | MIT / domínio público (blessing) / MIT / BSD-3-Clause / IJG, BSD-3-Clause, Zlib / BSD-3-Clause |
| enchant / libsecret / libgcrypt / libgpg-error | 2.3.3 / 0.20.5 / 1.12.0 / 1.61 | LGPL-2.1+ |
| libseccomp / bubblewrap / xdg-dbus-proxy | 2.6.0 / 0.11.2 / 0.1.7 | LGPL-2.1 / LGPL-2.0+ / LGPL-2.1+ |
| GStreamer + plugins base/good/bad (0.0.4: + pulseaudio, video4linux2, videoparsersbad) | 1.24.13 | LGPL-2.1+ (alguns plugins do conjunto bad: GPL-2.0+, BSD-2-Clause; ver o manifesto) |
| gst-libav / FFmpeg | 1.24.13 / 6.1.5 | LGPL-2.1+ (FFmpeg compilado sem as partes GPL e não livres) |
| Fontes Liberation | 2.1.5 | SIL OFL-1.1 |
| Certificados de CA (Mozilla) | 20260223 | MPL-2.0 (dados), GPL-2.0+ (script) |

Codecs de vídeo e áudio (H.264, AAC e outros) podem estar sujeitos a patentes
em alguns países. O Pionix distribui só o código-fonte aberto do FFmpeg e do
GStreamer, sem licenças de patente.

## Som e dispositivos (0.0.4)

| Componente | Versão | Licença |
|---|---|---|
| PulseAudio (servidor de som da sessão) | 17.0 | LGPL-2.1+ (alguns módulos com licença própria, ver o arquivo LICENSE do pacote) |
| alsa-plugins (plugin `pulse` do ALSA) | 1.2.12 | LGPL-2.1+ |
| SpeexDSP (reamostragem) / libsndfile / libltdl (libtool) | 1.2.1 / 1.2.2 / 2.4.6 | BSD-3-Clause / LGPL-2.1+ / LGPL-2.1+ |
| libgudev (udev para GObject: Gerenciador de dispositivos) | 238 | LGPL-2.1+ |

O módulo de animações de janelas do labwc (`external/package/labwc/pionix-anim/`)
é código original do Pionix OS, sob GPL-2.0 (a licença do labwc, ao qual ele é
ligado). Os demais arquivos originais do Pionix continuam sob MIT.

## SSH

| Componente | Versão | Licença |
|---|---|---|
| OpenSSH | 10.2p1 | BSD-3-Clause, BSD-2-Clause, domínio público |
| OpenSSL (libcrypto) | 3.6.2 | Apache-2.0 |

## Rede, áudio e Bluetooth

| Componente | Versão | Licença |
|---|---|---|
| iwd / ell | 3.10 / 0.81 | LGPL-2.1+, GPL-3.0+ (cliente) / LGPL-2.1+ |
| iw / wireless-regdb / libnl | 6.17 / 2026.05.30 / 3.11.0 | ISC / ISC / LGPL-2.1+ |
| BlueZ | 5.79 | GPL-2.0+, LGPL-2.1+ |
| alsa-lib / alsa-utils | 1.2.15.3 / 1.2.15.2 | LGPL-2.1+ / GPL-2.0 |
| openresolv | 3.13.2 | BSD-2-Clause |

O iwd traz o openresolv como dependência. Na imagem, o comando
`/sbin/resolvconf` é substituído pelo script do Pionix (MIT); os outros
arquivos do openresolv permanecem.

## Firmwares binários (proprietários, redistribuíveis)

Esses arquivos são distribuídos pelos fabricantes **somente em forma binária**,
sem modificações. São necessários para o boot e para o Wi-Fi e o Bluetooth
integrados do Raspberry Pi. Não existe código-fonte deles e nenhum deles foi
alterado pelo Pionix.

| Firmware | Versão | Licença / texto |
|---|---|---|
| Firmware de boot Raspberry Pi (`bootcode.bin`, `start.elf`, `fixup.dat`; no Pi 4 `start4.elf`, `fixup4.dat`) | commit `063bcab6c8a9` | redistribuível sem modificação, apenas para dispositivos Raspberry Pi; [legal/LICENCE.broadcom](legal/LICENCE.broadcom) |
| Wi-Fi Broadcom/Cypress (`brcm/brcmfmac*`, do linux-firmware), inclusive o do Pi 4, e firmwares de adaptadores Wi-Fi USB (Ralink/MediaTek `rt*.bin`, `mt7601u.bin`, Realtek `rtlwifi/`) | 20251011 | `LICENCE.broadcom_bcm43xx`, `LICENCE.cypress`, `LICENCE.ralink-firmware.txt`, `LICENCE.ralink_a_mediatek_company_firmware` e `LICENCE.rtlwifi_firmware.txt` em [legal/licenses/linux-firmware-20251011/](legal/licenses/linux-firmware-20251011/) |
| Bluetooth BCM4345C0 e afins (`brcm/*.hcd`, de LibreELEC/brcmfmac_sdio-firmware-rpi) | commit `6596d332eaad` | licença binária Broadcom/Cypress em [legal/licenses/brcmfmac_sdio-firmware-rpi-6596d332eaadd63e2413e3937715a084f61c39e2/LICENSE](legal/licenses/brcmfmac_sdio-firmware-rpi-6596d332eaadd63e2413e3937715a084f61c39e2/LICENSE) |

Aviso exigido pela licença do firmware Raspberry Pi:

```
Copyright (c) 2006, Broadcom Corporation.
Copyright (c) 2015, Raspberry Pi (Trading) Ltd
All rights reserved.
```

## Código-fonte (GPL/LGPL)

O `build.sh` obtém o código-fonte exato de cada componente e o verifica por hash
(Buildroot com `BR2_DOWNLOAD_FORCE_CHECK_HASHES=y`). As fontes desta versão
também são publicadas como arquivo junto à versão: `PionixOS-0.0.3-Alpha-all-sources.tar`,
gerado por `./build.sh legal-info`. Ele contém o manifesto, os textos de licença,
o código-fonte de todos os pacotes da imagem e a árvore de build do Pionix.
Ficam de fora apenas os binários sem fonte: os firmwares acima e a toolchain
pré-compilada.

As bibliotecas de runtime vêm da toolchain pré-compilada Bootlin
`aarch64--glibc--stable-2025.08-1`; o código-fonte correspondente (glibc 2.41,
GCC 14.3.0) é publicado pela Bootlin em
<https://toolchains.bootlin.com/downloads/releases/sources/>.

Ferramentas usadas só no build (não incluídas na imagem): Buildroot 2026.02.3
(GPL-2.0), genimage, dosfstools, mtools, host-e2fsprogs, Meson, Ninja, Rust
(para o librsvg).

O Pionix OS **não** contém nenhum componente, arquivo, código ou recurso gráfico
do Microsoft Windows nem de outros sistemas proprietários. A identidade visual
(logotipo, ícones, cursores, papéis de parede, tema) é original; veja
[docs/DESIGN.md](docs/DESIGN.md).
