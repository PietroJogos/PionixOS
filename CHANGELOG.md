# Changelog

Todas as mudanças relevantes do Pionix OS. Formato baseado em
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento
[SemVer](https://semver.org/lang/pt-BR/) com sufixo de estágio.

## [0.0.2-alpha] - 2026-12-19

Primeira interface gráfica: **Pionix Desktop**. Experimental (Pre-release).
A interface foi testada em emulador (QEMU, GPU virtual, renderização por
software); **ainda não foi testada em um Raspberry Pi 3 B+ físico com monitor.**

### Adicionado
- **Pionix Desktop** sobre Wayland: compositor labwc 0.9 (wlroots 0.19), sessão
  iniciada automaticamente no HDMI (tty1) pelo usuário `pionix`, com reserva
  automática GPU → renderização por software → console de texto.
- Área de trabalho com papel de parede, ícones (clique duplo abre, botão direito
  mostra opções) e menu de contexto (papel de parede, terminal, configurações,
  atualizar, sobre).
- Barra de tarefas: botão com o logotipo, pesquisa, janelas abertas (clique
  alterna/minimiza, botão do meio fecha, botão direito: minimizar, maximizar,
  fechar), rede, volume, notificações, relógio com data.
- Menu de aplicativos com pesquisa (apps e páginas de configuração), navegação
  por teclado e atalhos para Configurações, Arquivos e Desligar.
- Calendário mensal, painel de volume (com mudo e escolha de saída), painel de
  rede, central de notificações com "Não perturbe".
- Servidor de notificações (`org.freedesktop.Notifications`) com avisos de rede,
  USB conectado/removido, temperatura alta e subtensão; `pionix-notify`.
- Janelas móveis e redimensionáveis com minimizar/maximizar/fechar, encaixe nas
  bordas, Alt+Tab, Alt+F4, Super+setas; decoração e tema próprios.
- Diálogo Desligar / Reiniciar / Sair da sessão (também em Ctrl+Alt+Del e Super+X).
- **Configurações** com 9 categorias: Sistema (hardware real: placa, CPU,
  frequência, uso, RAM, armazenamento, temperatura, alimentação, kernel), Tela
  (resolução, taxa, escala, orientação com reversão automática; opções HDMI do
  `config.txt`), Personalização (tema claro/escuro, cor de destaque, papel de
  parede, ícones, barra de tarefas, relógio), Dispositivos (mouse, teclado,
  repetição, USB), Áudio (saída, volume, mudo, teste), Rede (Ethernet, Wi-Fi via
  iwd, Bluetooth via BlueZ, região), Idioma e região (português/inglês, layout do
  teclado, fuso horário, NTP, data/hora), Energia (desligar, reiniciar, perfil da
  CPU, desligar a tela) e Sobre.
- Aplicativos: Arquivos (navegação, abrir, nova pasta, renomear, excluir),
  Editor de texto, Terminal (foot), Monitor do sistema (top), Registros,
  Diagnóstico, Ajuda.
- Identidade visual original (MIT): logotipo, paleta, 4 papéis de parede SVG,
  10 ícones de aplicativos, 45 ícones de interface, tema de cursores gerado no
  build (14 formas, 3 tamanhos). Estudo de referências em `docs/DESIGN.md`.
- Interface em português do Brasil e inglês.
- Teclas mortas (acentos ´ ~ ^ ` e ç no teclado ABNT2) também no terminal: tabelas
  Compose do X11 (pacote `pionix-xcompose`, dados `nls/` do libX11, MIT, sem o libX11).
- Os aplicativos Pionix (Configurações, Arquivos, Editor) seguem o tema claro/escuro
  e a cor de destaque na hora, sem reiniciar; o terminal recebe as cores, a fonte
  e o título do Pionix (`~/.config/foot/foot.ini` gerado).
- Rede: Ethernet por DHCP (udhcpc), Wi-Fi (iwd + firmware CYW43455), Bluetooth
  (BlueZ), DNS via `resolvconf` próprio, hora por NTP com restauração da última hora.
- `pionix-admin`: auxiliar privilegiado com lista fechada de comandos, chamado
  via `sudo` pelo usuário gráfico; registro em `/var/log/pionix/admin.log`.
- Kernel: VC4 KMS, áudio bcm2835, brcmfmac, Bluetooth HCI UART, LAN78xx, cpufreq.
- Firmware do Bluetooth BCM4345C0 (`.hcd`) e carga, no boot, dos módulos de
  criptografia do kernel usados pelo iwd (`/etc/modules-load.d/pionix-wifi.conf`).
- Testes: `scripts/qemu/gui-test.py` (sessão gráfica completa em QEMU `virt`),
  kernel de teste virtio (`scripts/qemu/build-virt-kernel.sh`), verificação da
  imagem ampliada.

### Alterado
- SVG renderizado diretamente pelo librsvg (`pionix/svg.py`) e nenhum desenho
  cairo em Python: o Buildroot compila o PyGObject sem integração pycairo e o
  librsvg sem o carregador do GdkPixbuf. Sem isso, papel de parede, ícones e
  logotipo não apareciam (encontrado no teste em QEMU).
- `app_id` Wayland dos aplicativos = id do `.desktop` (`org.pionix.Settings` etc.),
  para a barra de tarefas reconhecer o ícone e o aplicativo de cada janela.
- `rc.xml` do labwc na sintaxe 0.9 (`<osd>` e `<range inner/outer>`).
- mdev substituído por eudev (necessário para libinput/wlroots).
- tty1 passa a entrar como usuário `pionix` (não root); a serial continua root.
- Partição raiz da imagem: 512 MiB → 1280 MiB (continua crescendo no 1º boot).
- `config.txt`: `dtoverlay=vc4-kms-v3d`, `dtparam=audio=on`, bloco gerenciado
  pelas Configurações.
- Fallback de renderização: a sessão considera que o labwc "iniciou" quando o
  `autostart` dele roda (marca em `$XDG_RUNTIME_DIR`), não pelo tempo de
  execução. No Pi emulado, uma falha que levava 20 s impedia a tentativa com
  pixman.
- Privacidade: a imagem passa a ser construída numa pasta de trabalho neutra.
  `verify-image.sh` falha se a imagem contiver o nome do usuário ou da máquina de
  build (compiladores Rust/Python/C gravam caminhos de build nos binários).

### Limitações conhecidas
- Ver "Limitações conhecidas" no `README.md` e o `BUILD_REPORT.md`.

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
