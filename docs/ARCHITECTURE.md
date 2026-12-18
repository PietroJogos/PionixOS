# Arquitetura do Pionix OS 0.0.1 Alpha

## Camadas

```
+---------------------------------------------------------------+
| Ferramentas Pionix: pionix-info, pionix-diag, pionix-power,   |
| pionix-keymap, pionix-help  (shell POSIX, /usr/sbin)          |
+---------------------------------------------------------------+
| Inicialização: BusyBox init + rcS Pionix (logado) + scripts   |
| S00 early/bootcount, S01 syslogd, S02 klogd, S10 mdev,        |
| S11 /boot, S12 expansão do rootfs, S20 teclado,               |
| S98 diagnóstico de boot, S99 tela inicial                     |
+---------------------------------------------------------------+
| Userland mínima: BusyBox, glibc, util-linux (sfdisk/partx),   |
| e2fsprogs (resize2fs), kbd (layouts), kmod                    |
+---------------------------------------------------------------+
| Kernel Linux (fork oficial Raspberry Pi, bcm2711_defconfig    |
| + fragmento Pionix, LOCALVERSION "-pionix"), ARM64            |
+---------------------------------------------------------------+
| Firmware de boot Raspberry Pi: bootcode.bin, start.elf,       |
| fixup.dat, config.txt, cmdline.txt, DTBs, overlays            |
+---------------------------------------------------------------+
| Hardware: Raspberry Pi 3 Model B+ (BCM2837B0, 4x Cortex-A53)  |
+---------------------------------------------------------------+
```

## Fluxo de boot

1. ROM do SoC lê `bootcode.bin` da partição FAT32.
2. `bootcode.bin` carrega o firmware da GPU `start.elf` (+ `fixup.dat`).
3. `start.elf` lê `config.txt` (`arm_64bit=1`, `kernel=Image`, `gpu_mem=64`,
   UART PL011 em GPIO14/15), escolhe `bcm2710-rpi-3-b-plus.dtb`, aplica
   `overlays/miniuart-bt.dtbo` e inicia o kernel com `cmdline.txt`.
4. O kernel monta `/dev/mmcblk0p2` (EXT4) como raiz e executa `/sbin/init` (BusyBox).
5. `/etc/inittab` monta os pseudo-sistemas de arquivos e chama `/etc/init.d/rcS`,
   que executa cada `S??*` e grava saída e código de retorno em
   `/var/log/pionix/init.log`.
6. `S99pionix-banner` mostra a tela inicial na HDMI (tty1) e na serial (ttyAMA0).
7. `getty` inicia o terminal com login automático em tty1 e ttyAMA0.

## Layout do cartão

| Partição | Tipo | Tamanho na imagem | Conteúdo |
|---|---|---|---|
| p1 `PIONIXBOOT` | FAT32 LBA (0x0C), bootável, início em 4 MiB | 256 MiB | firmware, `config.txt`, `cmdline.txt`, kernel `Image`, DTBs, overlays |
| p2 `pionix-root` | EXT4 (0x83) | 512 MiB → cresce até o fim do cartão no 1º boot | sistema de arquivos raiz |

A imagem tem ~772 MiB. No primeiro boot, `S12pionix-expand` usa `sfdisk` +
`partx` + `resize2fs` (online) para ocupar todo o cartão de 64 GB; a operação é
registrada em `/var/log/pionix/expand.log` e executada uma única vez.

## Estrutura do repositório

```
build.sh                      sistema de build (wrapper do Buildroot fixado)
external/                     árvore BR2_EXTERNAL "PIONIX"
  pionix.version              versão/estágio/arquitetura (fonte única)
  configs/pionix_<alvo>_defconfig
  board/<placa>/              config.txt, cmdline.txt, genimage, post-build/-image,
                              fragmentos de kernel e BusyBox, inittab
  board/common/overlay/       arquivos independentes de arquitetura (scripts Pionix)
  package/                    (futuro) pacotes nativos Pionix
scripts/                      check-deps, verify-image, qemu-boot-test, ferramentas
docs/                         documentação
legal/                        manifesto de licenças dos componentes da imagem
```

## Preparação para outras arquiteturas (x86 / x64)

- Cada alvo é um par `configs/pionix_<placa>_<arquitetura>_defconfig` +
  `board/<placa>/`; `./build.sh --target <placa>_<arquitetura>` escolhe o alvo.
  Um alvo PC x86-64 (ex.: `pc_x64`) pode reutilizar todo o `board/common/overlay`.
- Os scripts do overlay não assumem arquitetura: `pionix_arch_label` traduz
  `uname -m` (aarch64→ARM64, x86_64→x64, i?86→x86) e caminhos de dispositivo
  específicos de placa ficam isolados (`/dev/mmcblk0*` apenas nos scripts de
  boot/expansão, que se desativam quando a raiz não é `mmcblk0p2`).
- O kernel ARM64 já habilita `CONFIG_COMPAT` (userspace ARM 32 bits) e páginas
  de 4 KiB, pré-requisitos para futuras camadas Box86/Box64. A libc escolhida é a
  glibc, exigida por Box64/Wine.
- **Nada de Box86, Box64 ou Wine está incluído nesta versão** (aguardando autorização
  para a próxima etapa).
