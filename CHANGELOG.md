# Changelog

Todas as mudanças relevantes do Pionix OS. Formato baseado em
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento
[SemVer](https://semver.org/lang/pt-BR/) com sufixo de estágio.

## [0.0.1-alpha] - 2026-12-18

Primeira versão experimental (Pre-release). **Não testada em hardware físico.**

### Adicionado
- Sistema de build automatizado `build.sh` sobre Buildroot 2026.02.3 LTS (commit
  fixado e verificado), com verificação de dependências do host, staging seguro
  da árvore externa (permissões/finais de linha), empacotamento `.img` + `.img.xz`,
  `SHA256SUMS.txt`, verificação offline da imagem e teste de boot em QEMU.
- Árvore BR2_EXTERNAL `PIONIX` com alvo `rpi3bp_arm64` (Raspberry Pi 3 Model B+, ARM64).
- Kernel Linux do fork oficial Raspberry Pi (`bcm2711_defconfig`) com fragmento
  Pionix: versão `-pionix`, console HDMI por framebuffer, USB/HID embutidos,
  VFAT/EXT4, `CONFIG_COMPAT` e páginas de 4 KiB (preparação para Box86/Box64).
- Firmware de boot Raspberry Pi, `config.txt` e `cmdline.txt` próprios
  (64 bits, `gpu_mem=64`, HDMI forçado, UART PL011 em GPIO14/15).
- Imagem de cartão MBR: FAT32 `PIONIXBOOT` (256 MiB) + EXT4 `pionix-root` (512 MiB),
  com expansão automática e única da raiz para o cartão inteiro no primeiro boot.
- Identidade do sistema: `/etc/os-release`, `/etc/pionix-release`, hostname
  `pionix`, `/etc/issue`, motd e tela inicial "PIONIX OS / Version 0.0.1 Alpha".
- Terminal com login automático em HDMI (tty1) e serial (ttyAMA0).
- Comandos: `pionix-info`, `pionix-diag` (`--save`, `--export`), `pionix-power`,
  `pionix-shutdown`/`desligar`, `pionix-reboot`/`reiniciar`, `pionix-keymap`,
  `pionix-help`; `poweroff`, `reboot` e Ctrl+Alt+Del.
- Logs: `rcS` com registro de cada script (`init.log`), `boot.log` por boot
  (5 mantidos), contador de boots, `dmesg-boot.log`, `diag-boot.txt`, syslog
  persistente em `/var/log/messages` com rotação; relógio aproximado entre boots
  (o Pi não tem RTC).
- Documentação: README, arquitetura, roteiro de teste em hardware, relatório
  de build/testes, avisos de licenças de terceiros.

### Limitações conhecidas
- Ver a seção "Limitações conhecidas" do `README.md` e o `BUILD_REPORT.md`.
