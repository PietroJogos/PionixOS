# Changelog

Todas as mudanças relevantes do Pionix OS. Formato baseado em
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versionamento
[SemVer](https://semver.org/lang/pt-BR/) com sufixo de estágio.

## [0.0.4-alpha] - 2026-12-21

Áudio, memória, animações, Gerenciador de tarefas e de dispositivos.
Experimental (Pre-release). Parte da motivação vem do uso da 0.0.3 em um
Raspberry Pi 4 físico pelo mantenedor (áudio com problemas; cerca de 1 GB de
RAM com o YouTube). **As mudanças desta versão foram testadas só em emulador
(QEMU)**; os testes em hardware estão em [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md)
e as medições em [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

### Adicionado
- **Servidor de som PulseAudio 17** (por usuário, iniciado com a sessão):
  vários programas tocando ao mesmo tempo, volume por software também no HDMI,
  placas e fones USB usados assim que conectados (`module-switch-on-connect`),
  programas ALSA (aplay, foot, jogos) redirecionados por `/etc/asound.conf`
  (plugin `pulse` do alsa-plugins 1.2.12, com reserva direta no ALSA). O
  navegador toca pelo plugin `pulsesink` do GStreamer.
- Saídas com nomes claros (fones/P2, HDMI 1, HDMI 2, USB), escolha da saída
  padrão no painel de volume da barra, em Configurações → Áudio e em
  `pionix-volume output`; volume e mudo por saída; som de teste; o painel e o
  ícone acompanham mudanças feitas por outros programas (`pactl subscribe`).
- **Animações de janelas** no labwc (módulo próprio `pionix-anim`, GPL-2.0):
  abrir, fechar, minimizar, restaurar e maximizar, com modos completo, leve e
  desligado. Transições de menus, painéis, botões da barra e notificações no
  shell. Sombras das janelas e transparência da barra e dos menus.
- Configurações → Personalização → **Efeitos visuais**: perfil (automático,
  leve, completo), animações, sombras e transparência. No automático: sem GPU
  (renderização por software) = sem animações; até 1,5 GB de RAM (Pi 3 B+) =
  modo leve, sem sombras nem transparência; com GPU e mais memória = completo.
- **Gerenciador de tarefas** (`pionix-taskmgr`, Ctrl+Shift+Esc): processos com
  nome, ícone, PID, tipo, usuário, CPU, memória e quanto está na zram,
  ordenação, pesquisa, "Finalizar tarefa" (SIGTERM, depois SIGKILL) com
  processos essenciais protegidos; desempenho de CPU (por núcleo, frequência,
  temperatura, subtensão), memória, zram, GPU (v3d do Pi 4; no Pi 3 não há
  medida no kernel e isso é dito), disco e rede. `pionix-taskmgr --list` em
  modo texto.
- **Gerenciador de dispositivos** (`pionix-devmgr`): CPU, RAM, GPU, áudio, USB,
  Bluetooth, Wi-Fi, Ethernet, armazenamento, monitores (EDID), teclados,
  mouses e dispositivos sem driver, com fabricante, modelo, ID de hardware,
  driver, estado e diagnóstico; atualiza ao conectar ou remover (eventos udev
  via GUdev). `pionix-devmgr --list` em modo texto.
- `pionix-memguard`: o compositor, a barra e os serviços ficam protegidos do
  OOM killer (`oom_score_adj` −800) e as páginas web são as primeiras a sair
  (+500), para que falta de memória feche uma aba e não congele o desktop.
- Plugins do GStreamer `video4linux2` (decodificador H.264 da VideoCore,
  `v4l2h264dec`, quando o kernel expõe `/dev/video10`) e `videoparsersbad`.
- Testes: `scripts/qemu/mem-test.py` (memória por processo em 4 situações,
  1 GB e 4 GB, comparando versões); `gui-test.py` com placa de som USB
  emulada (o som é gravado num WAV e conferido), registro das animações,
  Gerenciador de tarefas (finaliza um processo pela interface) e de
  dispositivos (mouse USB conectado com o sistema ligado).

### Alterado
- **Navegador e memória**: sem composição pela GPU (Pi 3 B+, placas de até
  2 GB, ou sem driver vc4/v3d) o renderizador DMA-BUF do WebKit fica desligado:
  medido no emulador com 1 GB, o processo do próprio navegador (não o da
  página) caiu de 298 MB para 127 MB de PSS, também com `about:blank` e com uma
  janela WebKit mínima, sem código do Pionix. Limite por página de 75 % da RAM
  (perfil econômico; o WebKit soma à página também o que foi para a zram: com
  35 %, o limite da 0.0.3, a página do YouTube era encerrada com 400 MB ainda
  livres, e com 50 % com cerca de 500 MB livres) ou 25 % (máx. 1 GiB); buffer de vídeo (MSE) limitado a 24–64 MB; heap do
  JavaScript dimensionado para no máximo 512 MB (Pi 3 B+) ou 1 GB; VP8/VP9/AV1
  declarados como "exigem hardware", para os sites escolherem H.264; vídeo
  oferecido até 480p/30 no Pi 3 B+ e até 1080p no Pi 4 (60 quadros só com o
  decodificador de hardware); abas paradas há 20 minutos suspensas em
  qualquer placa. Preferências → Vídeo: qualidade, formatos e decodificação
  por hardware.
- **zram**: no Pi 3 B+ (até 1,5 GB) zstd com tamanho igual à RAM (antes:
  metade, lz4); no Pi 4, lz4 com metade da RAM (máx. 2 GB). MGLRU com
  `min_ttl_ms` (troca o *thrashing* pelo OOM killer); no Pi 3 B+ também
  `watermark_scale_factor` e `min_free_kbytes` maiores.
- "Monitor do sistema" passa a se chamar "Monitor do sistema (terminal)".
- `~/.asoundrc` não é mais gerado quando o PulseAudio está presente (a escolha
  de saída fica no servidor de som).

### Corrigido
- Áudio: a 0.0.3 tocava direto no ALSA (um programa por vez na saída, HDMI
  sem controle de volume no hardware, saída escolhida gravada em `~/.asoundrc`
  e ignorada por quem já estava aberto). Essas limitações conhecidas foram
  eliminadas com o servidor de som; se elas eram a causa exata dos problemas
  vistos no Pi 4 ainda precisa ser confirmado em hardware.
- Navegador com um vídeo do YouTube: no emulador com 1 GB a página da 0.0.3 era
  encerrada por falta de memória ("A página parou de funcionar"); na 0.0.4 ela
  continua aberta, sem OOM. Memória em uso no emulador com uma página simples:
  493 → 348 MiB (1 GB) e 724 → 409 MiB (4 GB); com o YouTube em 4 GB,
  1313 → 1083 MiB. Ocioso: 184 MiB (1 GB) e 226 MiB (4 GB), +3 a +15 MiB do
  servidor de som. Detalhes em [docs/PERFORMANCE.md](docs/PERFORMANCE.md).
- Barra de tarefas reiniciada (ao trocar idioma ou tema) voltava com o nome de
  processo `python3` e perdia a proteção contra o OOM killer: agora reinicia
  como `pionix-shell` (encontrado pelo teste da interface).
- Navegador: áudio Dolby/DTS (AC-3, E-AC-3, AC-4, DTS) agora é informado
  como não suportado (`isTypeSupported`, `canPlayType` e
  `mediaCapabilities.decodingInfo`). Os *sinks* de áudio do GStreamer os
  aceitam só para *passthrough* HDMI/S-PDIF, que o Pionix não configura; no
  emulador o YouTube chegou a escolher E-AC-3 5.1. Isso **não** resolveu o
  vídeo parado em 0:00 visto no emulador: nas mesmas horas a 0.0.3 também
  parou, então a causa não é da 0.0.4 (ver docs/PERFORMANCE.md).

## [0.0.3-alpha] - 2026-12-20

Raspberry Pi 4, **Pionix Browser** e SSH/SFTP. Experimental (Pre-release).
Testado em emulador (QEMU) e com o WebKitGTK real em ambiente de
desenvolvimento; **nenhum teste desta versão foi feito em um Raspberry Pi
físico**. O que foi testado e como está em
[docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

### Corrigido
- **Raspberry Pi 4 não inicializava** (LED verde piscando, a TV detectava o HDMI
  por alguns segundos e perdia o sinal). Causa: o `config.txt` da 0.0.2 forçava
  `start_file=start.elf` / `fixup_file=fixup.dat`, a imagem só tinha o firmware
  do Pi 3 (sem `start4.elf`/`fixup4.dat`) e só os device trees BCM2710. O
  bootloader do Pi 4 carregava um firmware que não é o dele e parava logo após a
  tela inicial. Agora a imagem traz o firmware de cada placa, os device trees
  BCM2711 (Pi 4 B, Pi 400, CM4) e o overlay `vc4-kms-v3d-pi4`, e o `config.txt`
  deixa a placa escolher o seu firmware.
- Navegador (encontrados pelos testes desta versão): o isolamento das páginas
  estava desligado (na API WebKit2 4.1 ele precisa ser ativado pelo aplicativo);
  o processo web abortava sem EGL (adicionado o softpipe do Mesa e `GDK_GL=gles`);
  páginas de erro entravam no histórico; o título da janela repetia o nome do
  navegador; ícones das páginas de erro apareciam como quadrados (agora são SVG);
  uma recusa de certificado às vezes chegava como "Operation was cancelled" e
  mostrava um erro genérico (agora a carga é repetida uma vez).
- **SSH recusava a conexão:** não havia servidor SSH na imagem. Agora há OpenSSH
  com SFTP (ver "Adicionado").
- A partição raiz é encontrada por PARTUUID (`50494f4e-02`, assinatura de disco
  fixa) em vez de `/dev/mmcblk0p2`: funciona também com boot por USB no Pi 4.
- Expansão da raiz, partição de boot e diagnóstico passam a detectar o disco de
  boot real (microSD ou USB), não um nome fixo.
- Senha de root vazia (`root::`) desde a 0.0.1: com o SSH disponível, qualquer
  usuário conectado poderia virar root com `su`. A senha de root agora é
  bloqueada; o login automático no console serial continua funcionando.
- Mensagem de login (`/etc/motd`), versão do shell e servidor de notificações
  mostravam 0.0.1/0.0.2: agora vêm de `external/pionix.version`.
- Aplicativos GTK pedem OpenGL ES (`GDK_GL=gles`): o Mesa do Pionix não tem
  OpenGL "desktop" e o libepoxy encerrava o navegador ao criar o contexto GL
  (encontrado no teste da imagem em QEMU).

### Adicionado
- **Raspberry Pi 4 Model B / Pi 400** na mesma imagem do Pi 3 B+: kernel com
  PCIe (BCM2711), xHCI (VL805), Ethernet GENET, controlador SD emmc2, driver 3D
  `v3d` (Mesa v3d + vc4), firmware Wi-Fi/Bluetooth CYW43455 do Pi 4 e duas
  saídas micro-HDMI com resolução pelo EDID do monitor.
- **Pionix Browser** (`pionix-browser`), navegador próprio sobre o motor
  **WebKitGTK 2.52** (código aberto, LGPL/BSD), com identidade visual do Pionix:
  barra de endereço que também pesquisa (DuckDuckGo, Google, Bing, Startpage ou
  Wikipédia), abas (reordenar, fechar com o botão do meio, abrir link em aba
  com Ctrl+clique), histórico com pesquisa, favoritos, gerenciador de downloads
  com notificações, tela cheia (F11), localizar na página, zoom, janela privada,
  página inicial com favoritos e mais visitados, restauração da sessão.
  HTTPS com validação de certificados pelo bundle de CAs do sistema; páginas de
  erro de certificado e de rede próprias; HTTPS-first para endereços digitados.
  Privacidade: cookies de terceiros bloqueados, prevenção de rastreamento (ITP),
  bloqueio de pop-ups, limpeza de dados, pedidos de permissão (localização,
  câmera, microfone). Processo web isolado com bubblewrap (namespaces próprios e
  filtro seccomp; o estado aparece em "Sobre o Pionix Browser"). Áudio/vídeo HTML5 via
  GStreamer (inclui decodificadores do FFmpeg/libav).
  Memória: com até 2 GB de RAM (Pi 3 B+, Pi 4 de 1–2 GB) as abas compartilham um único processo
  web, o cache é reduzido, a composição pela GPU fica desligada e abas em segundo
  plano são suspensas quando a memória livre fica abaixo de 160 MiB.
- **SSH e SFTP** (OpenSSH 10.2): desligado por padrão; ligado em Configurações →
  Rede → Acesso remoto, que pede uma senha para o usuário `pionix`. Login de
  root e senhas vazias recusados; SFTP interno (`internal-sftp`); chaves do
  servidor geradas no próprio aparelho no primeiro uso (nunca vêm na imagem).
  Sem monitor: arquivo `ssh` + `userconf.txt` na partição de boot.
- **Pendrives e HDs USB montados sozinhos** em `/media/<rótulo>` (FAT32, exFAT,
  NTFS, EXT4), com botão **Ejetar** no app Arquivos.
- Mesa **softpipe** (renderização OpenGL ES por software): o WebKitGTK precisa
  de EGL para iniciar o processo web; sem GPU utilizável (falha do driver,
  emulador) ele usa o softpipe. O compositor continua indo direto para o
  pixman quando não há driver vc4/v3d.
- **zram**: swap comprimida na RAM (metade da memória; lz4, zstd ou lzo-rle) para reduzir
  travamentos por falta de memória, principalmente no Pi 3 B+ com o navegador.
- Configurações: placa, CPU e recomendação de fonte de acordo com o modelo
  (Pi 4: 5,1 V / 3 A USB-C); a resolução escolhida vale para as duas saídas HDMI.
- `pionix-diag`: modelo da placa, estado de subtensão/limitação (`vcgencmd`),
  saídas DRM/HDMI, rede e disco de boot.
- `INSTALL.md` (instalação, Pi 4 sem imagem, SSH/SFTP, USB) e
  `docs/COMPATIBILITY.md`.
- Testes: `verify-image.sh` confere os arquivos de boot do Pi 4, o kernel, o
  navegador e o SSH; `qemu-boot-test.py` roda nas máquinas `raspi3b` e `raspi4b`;
  `gui-test.py` testa o navegador em sites reais, o SSH/SFTP a partir do host e
  um pendrive USB conectado com o sistema ligado; `scripts/check-i18n.py` confere
  as traduções.

### Alterado
- Alvo de build `rpi3bp_arm64` → `rpi_arm64` (`pionix_rpi_arm64_defconfig`,
  `external/board/raspberrypi/`).
- O arquivo de fontes passa a se chamar `PionixOS-<versão>-all-sources.tar`.
- O build compila o WebKitGTK sozinho e com paralelismo limitado pela memória do
  host (cada compilação chega a ~3,7 GB de RAM).
- Textos de "Raspberry Pi 3 B+" generalizados para Pi 3 B+ / Pi 4.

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
