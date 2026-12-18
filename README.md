# Pionix OS

**Sistema operacional leve, com identidade própria, para Raspberry Pi — baseado no kernel Linux.**

> ⚠️ **0.0.1 Alpha — experimental.** Não é estável e **não foi testado em hardware
> físico**. Os testes automatizados rodaram em emulador (QEMU `raspi3b`). Use apenas
> para testes; o primeiro teste no Raspberry Pi real está descrito em
> [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).

```
PIONIX OS
Version 0.0.1 Alpha
Architecture: ARM64
Hardware: Raspberry Pi 3 Model B+
System initialized.
```

## O que é esta versão

Primeira etapa do Pionix OS: uma base ARM64 mínima, só em modo texto, sem ambiente
gráfico, para o **Raspberry Pi 3 Model B+** (BCM2837B0, 4× Cortex-A53 1,4 GHz, 1 GB RAM).

| Item | Implementação |
|---|---|
| Kernel | Linux, fork oficial Raspberry Pi, ARM64, versão `*-pionix` |
| Boot | Firmware Raspberry Pi (`bootcode.bin`, `start.elf`), `config.txt`/`cmdline.txt` próprios |
| Partições | FAT32 `PIONIXBOOT` (256 MiB) + EXT4 `pionix-root` (cresce até ocupar o cartão no 1º boot) |
| Userland | BusyBox + glibc, util-linux, e2fsprogs, kbd, kmod |
| Terminal | Shell com login automático na HDMI (tty1) e na serial (ttyAMA0) |
| Teclado | USB HID embutido no kernel; layout padrão `us`, `br-abnt2` disponível |
| Vídeo | Console de texto HDMI (framebuffer do firmware) |
| Energia | `poweroff`/`desligar`, `reboot`/`reiniciar`, Ctrl+Alt+Del |
| Logs | `/var/log/pionix/` (boot, init, dmesg, diagnóstico) + `/var/log/messages` |

Leve: imagem de 34 MiB compactada (772 MiB descompactada), rootfs com 47 MiB, ~27 MiB
de RAM em uso após o boot (medido no emulador — ver [BUILD_REPORT.md](BUILD_REPORT.md)).

## Download e gravação

1. Baixe `PionixOS-0.0.1-Alpha-ARM64.img.xz` e `SHA256SUMS.txt` na
   [Pre-release v0.0.1-alpha](https://github.com/PietroJogos/PionixOS/releases/tag/v0.0.1-alpha).
2. Confira o SHA-256 (`sha256sum -c SHA256SUMS.txt --ignore-missing` ou
   `Get-FileHash` no PowerShell).
3. Grave no microSD com o **Raspberry Pi Imager** (*Use custom*) ou o **balenaEtcher**.
   O `.img.xz` pode ser gravado diretamente.
4. Coloque o cartão no Pi, conecte HDMI e teclado USB **antes** de ligar a fonte (5 V / 2,5 A).

Roteiro completo, resultados esperados e solução de problemas:
[docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).

## Comandos

```
pionix-help            lista de comandos
pionix-info            identificação do sistema
pionix-diag            diagnóstico (HDMI, teclado USB, SD, memória, temperatura, init)
pionix-diag --export   copia os logs para a partição FAT (pasta pionix-logs)
pionix-keymap br-abnt2 muda o layout do teclado (salvo entre boots)
poweroff | desligar    desliga (aguarde o LED verde parar e retire a energia)
reboot   | reiniciar   reinicia
```

## Compilar a partir do código-fonte

Requisitos: Linux x86-64 (Debian/Ubuntu ou WSL2), ~20 GB livres, 4+ GB de RAM,
acesso à internet. O build **não** precisa de root e **não** grava em discos físicos.

```bash
git clone https://github.com/PietroJogos/PionixOS.git
cd PionixOS
./build.sh check        # verifica dependências e indica o que instalar
./build.sh              # fetch + configure + build + package + verify
./build.sh qemu-test    # opcional: boot automatizado em QEMU raspi3b
```

Dependências (Debian/Ubuntu):

```bash
sudo apt-get install -y build-essential git rsync cpio unzip bc wget file \
  python3 xz-utils bzip2 fdisk mtools e2fsprogs qemu-system-arm
```

Resultado em `./`: `PionixOS-0.0.1-Alpha-ARM64.img`, `.img.xz` e `SHA256SUMS.txt`.
Diretório de trabalho: `~/pionix-build` (mude com `PIONIX_BUILD_DIR`). Em WSL,
mantenha `PIONIX_BUILD_DIR` no sistema de arquivos Linux (não em `/mnt/c`).

Outros comandos: `./build.sh --help` (`configure`, `build`, `package`, `verify`,
`legal-info`, `menuconfig`, `clean`).

## Estrutura

```
build.sh                    sistema de build
external/                   árvore Buildroot externa "PIONIX" (defconfig, placa, overlay)
scripts/                    check-deps, verify-image, qemu-boot-test
docs/                       ARCHITECTURE.md, HARDWARE_TEST.md
legal/                      manifesto de licenças dos componentes da imagem
BUILD_REPORT.md             relatório de compilação e testes desta versão
```

Detalhes em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Limitações conhecidas

- **Sem teste em hardware físico.** O QEMU não executa o firmware da GPU
  (`bootcode.bin`/`start.elf`), então `config.txt`, a seleção de DTB pelo firmware,
  a saída HDMI real e o controlador USB real **não** foram validados.
- O emulador modela o Raspberry Pi 3 **Model B**, não o B+; o DTB do B+ foi usado.
- Login automático como `root` **sem senha** (sistema de console, sem serviços de
  rede). Qualquer pessoa com teclado/serial tem acesso total. Defina uma senha com
  `passwd` se necessário.
- Sem rede configurada (Ethernet/Wi-Fi/Bluetooth não são inicializados), sem SSH,
  sem áudio, sem aceleração gráfica (sem driver VC4 KMS); apenas console de texto.
- Sem RTC: a data começa em 1970 ou na hora do último desligamento (sem NTP).
- `poweroff` apenas para o sistema; o Pi 3 B+ continua energizado (retire a fonte
  depois que o LED verde parar).
- O firmware da GPU Raspberry Pi é binário proprietário da Broadcom, redistribuível
  (licença em `LICENCE.broadcom`) — indispensável para dar boot no Pi.
- Interface gráfica, gerenciador de arquivos, aplicativos nativos, configurações e
  compatibilidade com aplicativos Windows (Wine/Box86/Box64) **não fazem parte**
  desta versão.

## Roteiro

| Versão | Escopo | Estado |
|---|---|---|
| 0.0.1 Alpha | Base ARM64, boot, terminal, teclado USB, HDMI, logs | **esta versão** |
| próximas | Interface gráfica original, gerenciador de arquivos, apps, configurações | aguardando autorização |
| futuras | Executáveis Windows 32/64 bits via Wine + Box86/Box64 | aguardando autorização |

## Licenças

Arquivos originais do Pionix OS: [MIT](LICENSE). Os componentes de terceiros
incluídos na imagem (Linux, BusyBox, glibc, util-linux, e2fsprogs, kbd, kmod, xz,
firmware Raspberry Pi) mantêm suas próprias licenças — ver
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) e [legal/](legal/).
O Pionix OS não contém nenhum componente do Windows.
