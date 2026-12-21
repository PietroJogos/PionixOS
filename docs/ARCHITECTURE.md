# Arquitetura do Pionix OS 0.0.4 Alpha

## Camadas

```
+---------------------------------------------------------------------+
| Aplicativos Pionix (Python 3 + GTK 3, /usr/lib/pionix):             |
|  Pionix Browser (WebKitGTK), Configurações, Arquivos, Editor;       |
|  Terminal = foot                                                    |
+---------------------------------------------------------------------+
| Pionix Desktop: pionix-shell (área de trabalho, barra de tarefas,   |
|  menu + pesquisa, calendário, rede, volume, notificações, energia)  |
|  + pionix-toplevel (C, lista de janelas) + pionix-idle (swayidle)   |
+---------------------------------------------------------------------+
| Compositor Wayland: labwc 0.9 (wlroots 0.19), decoração de janelas, |
|  tema e cursores Pionix; seatd (acesso ao vídeo/entrada sem root)   |
+---------------------------------------------------------------------+
| Gráficos: Mesa (vc4 + v3d; softpipe), EGL/GLES/GBM, ou pixman;     |
|  libinput, xkbcommon, GTK 3, librsvg, gtk-layer-shell, PyGObject    |
+---------------------------------------------------------------------+
| Serviços: eudev (+ montagem USB), D-Bus, iwd (Wi-Fi), BlueZ, udhcpc,|
|  ntpd, ALSA, OpenSSH (desligado por padrão), zram, sudo, syslogd    |
+---------------------------------------------------------------------+
| Inicialização: BusyBox init + rcS Pionix (logado) + scripts S??     |
+---------------------------------------------------------------------+
| Kernel Linux 6.12 (fork Raspberry Pi) "-pionix", ARM64: VC4 KMS,    |
|  V3D, PCIe + xHCI e GENET (Pi 4), áudio, brcmfmac, Bluetooth, zram  |
+---------------------------------------------------------------------+
| Firmware Raspberry Pi: start.elf (Pi 3) / start4.elf (Pi 4),        |
|  config.txt com seção [pi4], DTBs BCM2710 e BCM2711                 |
+---------------------------------------------------------------------+
| Hardware: Raspberry Pi 3 Model B+ (BCM2837B0, 1 GB) e               |
|  Raspberry Pi 4 Model B / Pi 400 (BCM2711, 1-8 GB)                  |
+---------------------------------------------------------------------+
```

## Fluxo de boot até a área de trabalho

1. **Pi 3 B+:** ROM → `bootcode.bin` → `start.elf`/`fixup.dat`.
   **Pi 4:** bootloader na EEPROM da placa → `start4.elf`/`fixup4.dat`
   (o `bootcode.bin` não é usado). Nenhum dos dois é forçado no `config.txt`:
   foi isso que impediu o Pi 4 de iniciar na 0.0.2.
   O firmware lê `config.txt` (`arm_64bit=1`, `dtoverlay=vc4-kms-v3d` — no Pi 4
   vira `vc4-kms-v3d-pi4` pelo `overlay_map.dtb` —, `dtparam=audio=on`,
   `miniuart-bt`, seção `[pi4]`), escolhe o device tree da placa
   (`bcm2710-rpi-3-b-plus.dtb`, `bcm2711-rpi-4-b.dtb`, `bcm2711-rpi-400.dtb`,
   `bcm2711-rpi-cm4.dtb`) e carrega o kernel. O `cmdline.txt` aponta a raiz por
   `root=PARTUUID=50494f4e-02` (assinatura de disco MBR fixa `0x50494f4e`),
   então a mesma imagem funciona no microSD ou num disco USB.
2. BusyBox init → `rcS` executa os scripts e registra cada um em
   `/var/log/pionix/init.log`:

   | Script | Função |
   |---|---|
   | S00pionix-early | contador de boots, rotação de logs |
   | S01syslogd, S02klogd | registro do sistema |
   | S10udevd, S11modules | eudev: dispositivos, módulos (vc4, som, Wi-Fi), regras de entrada; `S11modules` carrega `/etc/modules-load.d/pionix-wifi.conf` (criptografia AF_ALG do iwd) |
   | S11pionix-bootpart | `/boot` (FAT32) somente leitura (disco de boot detectado: microSD ou USB) |
   | S12pionix-expand | expansão única da raiz no 1º boot |
   | S13pionix-zram | swap comprimida na RAM (`zram0`, metade da memória) |
   | S20pionix-keymap | teclado do console |
   | S21pionix-power | perfil da CPU (cpufreq) |
   | S30dbus-daemon | barramento de sistema |
   | S40iwd, S40bluetoothd | Wi-Fi e Bluetooth |
   | S41pionix-net | DHCP na Ethernet + região do Wi-Fi |
   | S42pionix-time | restaura a hora salva + NTP |
   | S45pionix-desktop | `/run/user/1000` |
   | S50sshd | OpenSSH, só se ligado (`/etc/pionix/ssh-enabled`, ou arquivo `ssh` na partição de boot); gera as chaves do servidor no primeiro uso |
   | S70seatd | acesso a DRM/entrada para o grupo `video` |
   | S98/S99 | diagnóstico de boot e tela inicial |
3. tty1 (HDMI): login automático do usuário **`pionix`** (sem senha, uid 1000).
   `/etc/profile.d/pionix-desktop.sh` mostra uma contagem de 2 s (Ctrl+C = ficar no
   texto) e executa `pionix-session`.
   ttyAMA0 (serial): continua com login automático de `root` para manutenção.
4. `pionix-session` prepara o ambiente (XDG, idioma), gera a configuração do
   usuário (`pionix-config init`) e inicia `dbus-run-session labwc`. Sem driver
   de GPU vc4/v3d, vai direto para `WLR_RENDERER=pixman` (o único OpenGL seria o
   softpipe, mais lento). Se o labwc não chegar a iniciar, repete com pixman; se
   falhar de novo, mostra o registro e devolve o console de texto.
5. labwc lê `~/.config/labwc/autostart`: aplica a resolução salva, inicia
   `pionix-shell` e `pionix-idle`.

## Pionix Desktop

| Peça | Tecnologia | Função |
|---|---|---|
| labwc | C, wlroots, licença GPL-2.0 | compositor Wayland, janelas, decoração, atalhos, tema, sombras |
| pionix-anim (0.0.4) | C, módulo do labwc (GPL-2.0, código original) | animações de abrir, fechar, minimizar, restaurar e maximizar janelas |
| PulseAudio (0.0.4) | servidor de som da sessão do usuário `pionix` | mistura, volume por software (HDMI), escolha de saída, USB plugado na hora; programas ALSA passam por ele (`/etc/asound.conf`) |
| pionix-shell | Python + GTK 3 + gtk-layer-shell | superfícies *layer-shell*: fundo (área de trabalho), topo (barra), sobreposição (menus e painéis); servidor de notificações D-Bus |
| pionix-toplevel | C (protocolo wlr-foreign-toplevel) | eventos de janelas em JSON; comandos ativar/minimizar/maximizar/fechar |
| pionix-idle | swayidle + wlr-randr | desligar a tela por inatividade |
| pionix-settings | Python + GTK 3 | nove categorias; grava `~/.config/pionix/settings.json` |
| pionix-config | Python | gera GTK `settings.ini`/`gtk.css`, labwc `rc.xml`/`menu.xml`/`environment`/`autostart`/tema/`pionix-animations`, `foot.ini`; recarrega o labwc |
| perf.py (0.0.4) | Python | perfil de efeitos a partir do hardware: modo leve (RAM ≤ 1,5 GB), sem GPU = sem animações |
| pionix-taskmgr (0.0.4) | Python + GTK 3 | Gerenciador de tarefas: processos (`/proc`), CPU, RAM, zram, GPU (v3d `gpu_stats`), temperatura, disco, rede; finalizar tarefa (SIGTERM, depois SIGKILL) com processos essenciais protegidos |
| pionix-devmgr (0.0.4) | Python + GTK 3 + GUdev | Gerenciador de dispositivos: sysfs, `/proc`, device tree, EDID, hwdata; atualização por eventos udev |
| pionix-memguard (0.0.4) | shell POSIX (root) | ajusta `oom_score_adj`: desktop e serviços −800, páginas web +500 |
| pionix-admin | shell POSIX via `sudo -n` | única porta para ações de root, com lista fechada de comandos e validação de argumentos; registro em `/var/log/pionix/admin.log` |
| pionix-xcompose | dados `nls/` do libX11 (MIT) | tabelas Compose em `/usr/share/X11/locale` para teclas mortas no terminal (xkbcommon) |
| pionix-browser | Python + GTK 3 + WebKitGTK 2.52 (API WebKit2 4.1) | navegador; detalhes abaixo |
| automount | shell POSIX chamado por regra udev | monta partições USB em `/media/<rótulo>` (`nosuid,nodev`, dono `pionix`); `pionix-admin eject` desmonta e desliga |

Toda a interface lê um único arquivo de preferências; o shell e os aplicativos
Pionix observam o arquivo (Gio.FileMonitor; `pionix/livetheme.py` nos apps) e
aplicam mudanças de tema, cor, papel de parede e barra na hora.

Restrições do Buildroot que moldam o código: o PyGObject é compilado sem
integração pycairo e o librsvg sem o carregador do GdkPixbuf. Por isso nenhum
widget desenha com cairo em Python (fundos e cores vêm de CSS) e todo SVG é
renderizado por `pionix/svg.py` com `Rsvg.Handle`. O `app_id` Wayland de cada
aplicativo é o id do seu `.desktop` (via `GLib.set_prgname`).

### Privilégios

O usuário gráfico não é root. O `sudo` só permite
`/usr/libexec/pionix/pionix-admin`, que aceita apenas: `poweroff`, `reboot`,
`timezone`, `set-time`, `ntp`, `governor`, `keymap`, `wifi-country`,
`dhcp-renew`, `bootcfg` (5 chaves HDMI fixas), `export-logs`, `eject` (só
pontos em `/media`), `ssh on|off|status` e `set-password` (usuário `pionix`). Wi-Fi e Bluetooth
são controlados por D-Bus: a política do iwd libera o grupo `netdev` (o usuário
`pionix` faz parte dele) e a do BlueZ libera chamadas a `org.bluez` para todos
os usuários locais (padrão do BlueZ).

### Pionix Browser

`/usr/lib/pionix/pionix/browser/`: `app.py` (aplicação GTK única
`org.pionix.Browser`, downloads, preferências, histórico/favoritos), `window.py`
(janela, abas, barra de endereço, páginas de erro, permissões, tela cheia,
memória), `engine.py` (contexto WebKit, privacidade, perfil de memória),
`store.py` (JSON com gravação atômica e adiada), `pages.py` (páginas internas
`pionix:`, todo texto escapado).

- Gráficos: o WebKitGTK exige um display EGL. Com GPU (vc4 no Pi 3, v3d no
  Pi 4) usa o Mesa do hardware; sem GPU utilizável, o Mesa softpipe. Como o
  Mesa só tem OpenGL ES, a sessão define `GDK_GL=gles` para o GTK.
- Motor: WebKitGTK 2.52 com GStreamer (áudio/vídeo; `gst1-libav` para H.264/AAC),
  libsoup 3 + glib-networking/GnuTLS (TLS, certificados de
  `/etc/ssl/certs/ca-certificates.crt`), bubblewrap + xdg-dbus-proxy (isolamento
  do processo web).
- Certificado inválido: a carga é recusada e aparece a página
  "Conexão não segura". Continuar exige um clique em "Avançado" que usa um token
  de uso único da aba; a exceção vale para aquele host até fechar o navegador.
- HTTPS-first: endereço digitado sem esquema vai para `https://` (para nomes
  públicos); se falhar, a página de erro oferece HTTP.
- Perfil econômico (RAM ≤ 2 GiB ou "Economia de memória" ligada): abas da janela
  compartilham um processo web, cache `DOCUMENT_BROWSER`, sem page cache, sem
  composição pela GPU e suspensão da aba menos usada quando `MemAvailable` < 160 MiB.
- 0.0.4: sem composição pela GPU, `WEBKIT_DISABLE_DMABUF_RENDERER=1` (o
  renderizador DMA-BUF custava ~170 MB no processo do navegador sem GPU);
  limite de memória do processo web de 75 % (econômico) ou 25 % da RAM
  (máx. 1 GiB), com encerramento da página que passar do limite (o WebKit
  conta memória residente mais a que está na zram); se o sistema inteiro
  ficar sem memória antes, o OOM killer do kernel encerra primeiro as páginas
  (`pionix-memguard`);
  buffer de vídeo (MSE) limitado (`MSE_MAX_BUFFER_SIZE`); heap do JavaScript
  dimensionado para no máximo 1 GiB (`JSC_forceRAMSize`); abas sem uso há 20 min
  suspensas; VP8/VP9/AV1 marcados como "exigem decodificador de hardware"
  (`media-content-types-requiring-hardware-support`), o que faz os sites
  escolherem H.264; um script de usuário limita tamanho e quadros/s oferecidos
  (`MediaSource.isTypeSupported`, `canPlayType`, `mediaCapabilities.decodingInfo`):
  480p no modo leve, 1080p nos demais. O mesmo script informa áudio Dolby/DTS
  (AC-3, E-AC-3, AC-4, DTS) como não suportado: os *sinks* do GStreamer só os
  aceitam para *passthrough* HDMI/S-PDIF, que o Pionix não configura. Com o decodificador da VideoCore (`bcm2835-codec`, `/dev/video10`)
  presente, o GStreamer usa `v4l2h264dec`.
- Dados: `~/.config/pionix/browser.json` (preferências),
  `~/.local/share/pionix/browser/` (histórico, favoritos, sessão, cookies,
  cache do WebKit). A janela privada usa um contexto efêmero: nada vai para o
  disco.

### SSH e SFTP

OpenSSH 10.2 (`/etc/ssh/sshd_config` do Pionix): só o usuário `pionix`, sem root,
sem senha vazia, `internal-sftp`, sem encaminhamento de X11/agente. Desligado
por padrão. Configurações → Rede → Acesso remoto chama `pionix-admin
set-password` (senha lida da entrada padrão, nunca na linha de comando nem no
registro) e `pionix-admin ssh on|off`. As chaves do servidor não vêm na imagem
(o `post-build.sh` as remove): `S50sshd` as gera no primeiro uso, diferentes em
cada aparelho.

## Layout do cartão

| Partição | Tipo | Tamanho na imagem | Conteúdo |
|---|---|---|---|
| p1 `PIONIXBOOT` | FAT32 LBA (0x0C), bootável, início em 4 MiB | 256 MiB | firmware, `config.txt`, `cmdline.txt`, kernel `Image`, DTBs, overlays |
| p2 `pionix-root` | EXT4 (0x83) | 1280 MiB → cresce até o fim do cartão no 1º boot | sistema de arquivos raiz |

## Estrutura do repositório

```
build.sh                        sistema de build (wrapper do Buildroot fixado)
external/                       árvore BR2_EXTERNAL "PIONIX"
  pionix.version                versão/estágio/arquitetura (fonte única)
  configs/pionix_<alvo>_defconfig
  package/                      labwc, gtk-layer-shell, swayidle, pionix-toplevel, pionix-xcompose
  board/raspberrypi/            config.txt, cmdline.txt, genimage, post-build/-image,
                                fragmentos de kernel e BusyBox, inittab
  board/common/users.table      usuário gráfico pionix
  board/common/art/             gerador dos cursores
  board/common/overlay/         scripts, apps Python, arte (SVG), configuração
scripts/                        check-deps, verify-image, qemu-boot-test,
                                qemu/ (kernel de teste virt + teste da interface)
docs/                           ARCHITECTURE, COMPATIBILITY, DESIGN, HARDWARE_TEST, design/
legal/                          manifesto de licenças dos componentes da imagem
```

## Testes em emulador

- `scripts/qemu-boot-test.py` (máquinas `raspi3b` e `raspi4b`, kernel e DTB
  reais da imagem): boot, console, teclado USB (só `raspi3b`: a `raspi4b` do
  QEMU não emula PCIe/USB), raiz por PARTUUID, zram, expansão, persistência,
  desligamento e o **retorno ao texto** quando não há GPU. O QEMU carrega o
  kernel direto: o firmware `start4.elf` e o bootloader EEPROM do Pi 4 não são
  executados.
- `scripts/qemu/gui-test.py` (máquina `virt`, `virtio-gpu`): a raiz da imagem com
  um kernel de teste compilado da mesma fonte + virtio. Exercita a sessão gráfica
  completa com renderização por software (o QEMU não emula a VideoCore), o
  Pionix Browser em sites reais, SSH/SFTP a partir do host e um pendrive USB
  conectado com o sistema ligado.
  Na 0.0.4 também: uma placa de som USB emulada (`usb-audio`) cuja saída o QEMU
  grava num WAV conferido no host, o registro das animações do labwc, o
  Gerenciador de tarefas e o de dispositivos (inclusive um mouse USB conectado
  com o sistema ligado) e as configurações de memória.
- `scripts/qemu/mem-test.py` (0.0.4): mede a memória (`/proc/meminfo`, zram e
  PSS/RSS/swap de cada processo por `smaps_rollup`) com o desktop parado, com
  uma página simples, com um vídeo do YouTube e depois de fechar o navegador,
  com 1 GB e 4 GB de RAM; usado para comparar versões.

## Preparação para outras arquiteturas

- Cada alvo é `configs/pionix_<placa>_<arquitetura>_defconfig` + `board/<placa>/`;
  o overlay comum e todo o Pionix Desktop (Python/GTK, labwc) não dependem de
  arquitetura.
- O kernel ARM64 mantém `CONFIG_COMPAT` e páginas de 4 KiB, e a libc é glibc —
  pré-requisitos de futuras camadas Box86/Box64/Wine. **Nada disso está incluído**
  (aguardando autorização).
