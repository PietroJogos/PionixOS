# Avisos de terceiros (Third-party notices)

A imagem do Pionix OS 0.0.1 Alpha é montada a partir dos componentes de código
aberto abaixo (e do firmware de boot da Raspberry Pi). Cada um mantém sua licença
original; os arquivos originais do Pionix OS estão sob a [licença MIT](LICENSE).
O manifesto gerado pelo Buildroot (`make legal-info`) está em
[legal/manifest.csv](legal/manifest.csv) e os textos de licença em
[legal/licenses/](legal/licenses/).

| Componente | Versão | Licença | Na imagem |
|---|---|---|---|
| Linux (fork Raspberry Pi) | 6.12.61, commit `21b410140c47` | GPL-2.0 (DTBs: GPL-2.0 / MIT) | kernel `Image`, módulos, DTBs, overlays |
| BusyBox | 1.37.0 | GPL-2.0, bzip2-1.0.4 | init, shell, utilitários |
| GNU C Library (toolchain Bootlin 2025.08-1) | 2.41 | LGPL-2.1+ | bibliotecas em `/lib` |
| GCC runtime (libgcc, libstdc++) | 14.3.0 | GPL-3.0 com GCC Runtime Library Exception | bibliotecas em `/lib`, `/usr/lib` |
| util-linux | 2.41.4 | GPL-2.0+, BSD-4-Clause, LGPL-2.1+ (libblkid, libfdisk, libmount), BSD-3-Clause (libuuid), BSD-2-Clause (xxhash), ISC (rfkill), MIT (hardlink, flock) | sfdisk, partx, lsblk, ... |
| e2fsprogs | 1.47.3 | GPL-2.0, MIT-like com cláusula de publicidade (libss, libet) | e2fsck, resize2fs |
| kbd | 2.9.0 | GPL-2.0+ | loadkeys, layouts de teclado |
| kmod | 33 | LGPL-2.1+ (lib), GPL-2.0+ (ferramentas) | modprobe, lsmod |
| xz | 5.8.3 | Domínio público, 0BSD, GPL-2.0+, GPL-3.0+, LGPL-2.1+ | liblzma, xz |
| Scripts de init do Buildroot (initscripts, skeleton, urandom-scripts) | 2026.02.3 | GPL-2.0 | `/etc/init.d` (parcial) |
| Firmware Raspberry Pi | commit `063bcab6c8a9` | Binário proprietário redistribuível sem modificação, apenas para dispositivos Raspberry Pi (o Buildroot o classifica como "BSD-3-Clause"); ver [legal/LICENCE.broadcom](legal/LICENCE.broadcom) | `bootcode.bin`, `start.elf`, `fixup.dat` |

Ferramentas usadas só no build (não incluídas na imagem): Buildroot 2026.02.3
(GPL-2.0), toolchain Bootlin aarch64 glibc stable 2025.08-1, genimage, dosfstools,
mtools, host-e2fsprogs.

## Código-fonte (GPL/LGPL)

O código-fonte exato de cada componente é obtido e verificado por hash pelo
`build.sh` (Buildroot com `BR2_DOWNLOAD_FORCE_CHECK_HASHES=y`). As fontes
correspondentes a esta versão também são publicadas como arquivo na
Pre-release `v0.0.1-alpha` (`PionixOS-0.0.1-Alpha-sources.tar`, gerado por
`./build.sh legal-info`): Linux, BusyBox, util-linux, e2fsprogs, kbd, kmod, xz,
textos de licença e a árvore de build do Pionix.

As bibliotecas de runtime vêm da toolchain pré-compilada Bootlin
`aarch64--glibc--stable-2025.08-1`; o código-fonte correspondente (glibc 2.41,
GCC 14.3.0) é publicado pela Bootlin em
<https://toolchains.bootlin.com/downloads/releases/sources/>.

## Firmware Raspberry Pi

O firmware da GPU é necessário para inicializar qualquer Raspberry Pi; ele é
distribuído pela Raspberry Pi Ltd em forma binária, sem modificações, e só pode ser
usado com dispositivos Raspberry Pi. Aviso exigido pela licença:

```
Copyright (c) 2006, Broadcom Corporation.
Copyright (c) 2015, Raspberry Pi (Trading) Ltd
All rights reserved.
```

Texto completo e isenção de garantias: [legal/LICENCE.broadcom](legal/LICENCE.broadcom).

O Pionix OS **não** contém nenhum componente, arquivo ou código do Microsoft Windows.
