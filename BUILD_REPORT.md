# Relatório de build e testes — Pionix OS 0.0.1 Alpha

- **Data:** 2026-12-18 (UTC)
- **Alvo:** `rpi3bp_arm64` — Raspberry Pi 3 Model B+ (BCM2837B0), ARM64
- **Situação:** compilado e testado em emulador. **Não testado em hardware físico.**

Todas as evidências citadas estão em [tests/results/v0.0.1-alpha/](tests/results/v0.0.1-alpha/).
Nenhum resultado foi simulado: os números abaixo foram copiados dos logs dessa pasta.

## 1. Ambiente de build

| Item | Valor |
|---|---|
| Host | Windows 11 + WSL2, Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2 x86_64 |
| CPU / RAM do host | 12 threads / 15,6 GiB |
| GCC do host | 15.2.0 (Ubuntu 15.2.0-16ubuntu1) |
| Buildroot | 2026.02.3 LTS, commit `679b9ead7620bbf193620d1ebf56f53c1764d37a` (verificado pelo `build.sh`) |
| Toolchain | Bootlin aarch64 glibc stable 2025.08-1 (GCC 14.3.0, binutils 2.43.1, glibc 2.41) |
| Kernel | Linux 6.12.61 (fork raspberrypi/linux `21b410140c47`), `bcm2711_defconfig` + `linux-pionix.fragment` → `6.12.61-pionix` |
| Firmware RPi | raspberrypi/firmware `063bcab6c8a9` |

**Verificação de dependências** (`./build.sh check`): todas as ferramentas obrigatórias
presentes, exceto `cpio`, que faltava e não podia ser instalado com `sudo` (senha exigida).
Foi instalado sem root em `~/.local/pionix-hosttools` com
`scripts/fetch-hosttools-nosudo.sh cpio` (pacote oficial do Ubuntu via `apt-get download`).

## 2. Compilação

| Etapa | Resultado |
|---|---|
| Build completo inicial (`./build.sh build`) | **OK**, exit 0, 31 min 3 s |
| Recompilações incrementais (correções da seção 5) | OK, exit 0 |
| `make legal-info` | OK |

Artefatos:

| Arquivo | Tamanho | SHA-256 |
|---|---|---|
| `PionixOS-0.0.1-Alpha-ARM64.img` | 809 500 672 B (772 MiB) | `7842fee51a898a12b72b1b875106d810927d92a28d62848837d147f63d98d9d5` |
| `PionixOS-0.0.1-Alpha-ARM64.img.xz` | 35 634 732 B (34 MiB) | `5cf2922a7defb2ef6fc01ae9e9c02aaa3027dbe7d5e9cc75128cb4fdced81b03` |
| `PionixOS-0.0.1-Alpha-sources.tar` | 259 MiB | `8cdce4d6a08470c4943a750bcb8842ca5885e1af81caaaab709e9789a0f54e42` |

`sha256sum -c SHA256SUMS.txt` → `OK` para as duas imagens.

Composição: rootfs com 47 MiB usados (29 MiB são módulos do kernel), partição de boot
com 27 MiB usados.

## 3. Verificação offline da imagem — 88/88 PASS

`./build.sh verify` ([verify-image.log](tests/results/v0.0.1-alpha/verify-image.log)),
sem root e sem dispositivos de loop:

- Tabela MBR com 2 partições alinhadas a 1 MiB: p1 `0x0C` FAT32 LBA bootável
  (início 4 MiB, 256 MiB), p2 `0x83` (512 MiB).
- FAT32 `PIONIXBOOT` íntegra (`fsck.fat -n`); presentes `bootcode.bin`, `start.elf`,
  `fixup.dat`, `config.txt` (`arm_64bit=1`, `kernel=Image`, `hdmi_force_hotplug=1`),
  `cmdline.txt` (1 linha, `root=/dev/mmcblk0p2`, `console=tty1`), `Image`
  (ARM64, 4K pages, `6.12.61-pionix`), DTBs 3B e 3B+ (modelo `Raspberry Pi 3 Model B+`),
  overlays.
- EXT4 `pionix-root` limpo (`e2fsck -fn`), extents e `resize_inode` (crescimento online).
- `os-release` = Pionix OS 0.0.1 Alpha, hostname `pionix`, gettys em tty1 e ttyAMA0,
  scripts Pionix com modo 0755, `/var/log` persistente, `resize2fs`/`sfdisk`/`partx`/
  `loadkeys` presentes, layout `br-abnt2`, userland aarch64.
- Kernel: `-pionix`, `USB_DWCOTG`, `USB_HID`, `HID_GENERIC`, `FB_BCM2708`,
  `FRAMEBUFFER_CONSOLE`, `VT_CONSOLE`, `VFAT_FS`, `EXT4_FS`, `COMPAT`, 4K pages,
  `IKCONFIG_PROC` embutidos; `DEVPORT` desativado.
- Nenhuma ocorrência do nome de usuário ou do nome da máquina de build na imagem.

## 4. Teste de boot em emulador — 24/24 PASS

`./build.sh qemu-test` com QEMU 10.2.1, máquina `raspi3b`, 1 GiB, cópia da imagem
ampliada para 2 GiB, teclado `usb-kbd` ([results.txt](tests/results/v0.0.1-alpha/results.txt)):

| # | Verificação | Resultado |
|---|---|---|
| 1 | Imagem de teste preparada (cópia, 772 MiB → 2 GiB) | PASS |
| 2 | Overlay `miniuart-bt` do `config.txt` aplicado ao DTB (emulando o firmware) | PASS |
| 3 | Tela inicial na serial (boot 1) | PASS — 26,4 s após ligar (emulado) |
| 4 | Terminal: shell com login automático em ttyAMA0 | PASS |
| 5 | Sistema se identifica como Pionix OS | PASS |
| 6 | Kernel `6.12.61-pionix` em aarch64 | PASS |
| 7 | `pionix-info` | PASS |
| 8 | Expansão da raiz no 1º boot (512 MiB → 1743 MiB no cartão de 2 GiB) | PASS |
| 9 | Console HDMI por framebuffer (fb0 800×480 + tty1) | PASS |
| 10 | Teclado USB detectado pelo kernel (`Handlers=sysrq kbd leds event0`) | PASS |
| 11 | Teclas digitadas no teclado USB chegam ao shell da tty1 | PASS (1ª tentativa) |
| 12 | Framebuffer HDMI mostra texto (screendump) | PASS — [captura](tests/results/v0.0.1-alpha/hdmi-boot1.png) |
| 13 | `pionix-diag` | PASS — `RESULT: 13 OK, 0 WARN` |
| 14 | Todos os scripts de init com rc=0 (`init.log`) | PASS |
| 15 | Nenhum Oops/BUG/panic no boot 1 | PASS |
| 16 | `reboot` reinicia | PASS |
| 17-18 | Boot 2: tela inicial (24,0 s) e terminal | PASS |
| 19 | Contador de boots persistiu (2) | PASS |
| 20 | Log do boot anterior mantido (`boot.log.1`) | PASS |
| 21 | Expansão executada uma única vez | PASS |
| 22 | Desligamento do boot 1 registrado | PASS |
| 23 | Nenhum Oops/BUG/panic no boot 2 | PASS |
| 24 | `poweroff` encerra (`reboot: Power down`) | PASS |

Consumo medido no emulador logo após o boot (`free -m`): **26-27 MiB de RAM usados**,
876 MiB disponíveis de 918 MiB visíveis ao Linux (`gpu_mem=64`); processos de
usuário em execução: `syslogd`, `klogd`, `mdev` e os shells.

Avisos do kernel vistos no QEMU e considerados **artefatos do emulador**: expansor
de GPIO do firmware (`raspberrypi-exp-gpio ... Failed to get GPIO`, LEDs e regulador
da câmera), `bcm2835-aux-uart` (mini UART não utilizável) e `mmc1: Timeout` (chip
Wi-Fi SDIO não emulado). Precisam ser reavaliados no hardware real.

## 5. Problemas encontrados durante os testes e corrigidos

| # | Problema (evidência) | Correção |
|---|---|---|
| 1 | String de versão do kernel continha o usuário/nome da máquina de build e o fuso horário local | `KBUILD_BUILD_USER=pionix`, `KBUILD_BUILD_HOST=pionix-build`, `TZ=UTC` no `build.sh` |
| 2 | `libstdc++.so.*-gdb.py` (inútil no alvo) continha caminhos do host | removido no `post-build.sh` |
| 3 | Serial muda no QEMU: sem o firmware, o overlay `miniuart-bt` não é aplicado e a PL011 fica com o Bluetooth | o teste aplica o overlay com `fdtoverlay`, como o firmware faz no Pi real |
| 4 | `S10mdev` do Buildroot retornava rc=123 (status do coldplug, não do daemon) | `S10mdev` próprio do Pionix |
| 5 | **Oops do kernel** (`read_port`): `kbdrate` sem VT recorre ao `/dev/port` (E/S x86), que quebra no ARM64 | `CONFIG_DEVPORT` desativado; o teste chama `kbdrate` com stdin na tty1 |
| 6 | Teste de teclado instável (`tooouch`): atraso da emulação dispara o autorepeat | o teste reduz o autorepeat durante a digitação e tenta 2 vezes |
| 7 | Falso positivo na busca de Oops (`mmc_debug:` casava com `bug:`) | expressão exata, sensível a maiúsculas |
| 8 | `crond` rodando sem nenhuma tarefa | serviço removido (menos RAM/CPU) |

## 6. O que NÃO foi testado (limitações dos testes)

- **Hardware físico**: nenhum teste em Raspberry Pi 3 Model B+ real.
- **Firmware da GPU**: o QEMU carrega kernel e DTB diretamente; `bootcode.bin`,
  `start.elf`, `config.txt` (incluindo `gpu_mem`, `hdmi_force_hotplug`, overlays) e a
  leitura de `cmdline.txt` pelo firmware não foram executados.
- **Modelo da placa**: o QEMU emula o Pi 3 **Model B** (não B+) com o DTB do B+;
  diferenças de Ethernet (LAN7515), Wi-Fi/BT, PMIC e clock de 1,4 GHz não foram exercitadas.
- **HDMI real** (EDID, resoluções, monitores) e **controlador USB real** (dwc_otg físico,
  hubs, teclados diversos) — apenas os modelos do QEMU.
- **Desempenho e tempo de boot reais**: os tempos acima são da emulação TCG.
- **Cartão de 64 GB**: a expansão foi testada com 2 GiB; no cartão real o mesmo
  caminho (sfdisk + partx + resize2fs online) deve levar a ~58 GiB, sem verificação.
- **Layout `br-abnt2`**: arquivo presente na imagem; carregamento não testado.
- **Ctrl+Alt+Del**: configurado no `inittab`; não exercitado no teste.

## 7. Como reproduzir

```bash
./build.sh            # check, fetch, configure, build, package, verify
./build.sh qemu-test  # 24 verificações em QEMU raspi3b
./build.sh legal-info # licenças + PionixOS-0.0.1-Alpha-sources.tar
```

Teste no hardware real: [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
