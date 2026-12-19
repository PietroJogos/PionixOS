# Arquitetura do Pionix OS 0.0.2 Alpha

## Camadas

```
+---------------------------------------------------------------------+
| Aplicativos Pionix (Python 3 + GTK 3, /usr/lib/pionix):             |
|  Configurações, Arquivos, Editor de texto; Terminal = foot           |
+---------------------------------------------------------------------+
| Pionix Desktop: pionix-shell (área de trabalho, barra de tarefas,   |
|  menu + pesquisa, calendário, rede, volume, notificações, energia)  |
|  + pionix-toplevel (C, lista de janelas) + pionix-idle (swayidle)   |
+---------------------------------------------------------------------+
| Compositor Wayland: labwc 0.9 (wlroots 0.19), decoração de janelas, |
|  tema e cursores Pionix; seatd (acesso ao vídeo/entrada sem root)   |
+---------------------------------------------------------------------+
| Gráficos: Mesa (Gallium vc4, EGL/GLES2/GBM) ou pixman (software);   |
|  libinput, xkbcommon, GTK 3, librsvg, gtk-layer-shell, PyGObject    |
+---------------------------------------------------------------------+
| Serviços: eudev, D-Bus, iwd (Wi-Fi), BlueZ, udhcpc, ntpd, ALSA,     |
|  sudo (só pionix-admin), syslogd                                    |
+---------------------------------------------------------------------+
| Inicialização: BusyBox init + rcS Pionix (logado) + scripts S??     |
+---------------------------------------------------------------------+
| Kernel Linux 6.12 (fork Raspberry Pi) "-pionix", ARM64, com VC4 KMS,|
|  áudio bcm2835, brcmfmac (Wi-Fi), Bluetooth HCI UART, cpufreq       |
+---------------------------------------------------------------------+
| Firmware Raspberry Pi: bootcode.bin, start.elf, config.txt (+KMS)   |
+---------------------------------------------------------------------+
| Hardware: Raspberry Pi 3 Model B+ (BCM2837B0, 4x Cortex-A53, 1 GB)  |
+---------------------------------------------------------------------+
```

## Fluxo de boot até a área de trabalho

1. ROM → `bootcode.bin` → `start.elf` lê `config.txt` (`arm_64bit=1`,
   `dtoverlay=vc4-kms-v3d`, `dtparam=audio=on`, `miniuart-bt`) → kernel.
2. BusyBox init → `rcS` executa os scripts e registra cada um em
   `/var/log/pionix/init.log`:

   | Script | Função |
   |---|---|
   | S00pionix-early | contador de boots, rotação de logs |
   | S01syslogd, S02klogd | registro do sistema |
   | S10udevd, S11modules | eudev: dispositivos, módulos (vc4, som, Wi-Fi), regras de entrada; `S11modules` carrega `/etc/modules-load.d/pionix-wifi.conf` (criptografia AF_ALG do iwd) |
   | S11pionix-bootpart | `/boot` (FAT32) somente leitura |
   | S12pionix-expand | expansão única da raiz no 1º boot |
   | S20pionix-keymap | teclado do console |
   | S21pionix-power | perfil da CPU (cpufreq) |
   | S30dbus-daemon | barramento de sistema |
   | S40iwd, S40bluetoothd | Wi-Fi e Bluetooth |
   | S41pionix-net | DHCP na Ethernet + região do Wi-Fi |
   | S42pionix-time | restaura a hora salva + NTP |
   | S45pionix-desktop | `/run/user/1000` |
   | S70seatd | acesso a DRM/entrada para o grupo `video` |
   | S98/S99 | diagnóstico de boot e tela inicial |
3. tty1 (HDMI): login automático do usuário **`pionix`** (sem senha, uid 1000).
   `/etc/profile.d/pionix-desktop.sh` mostra uma contagem de 2 s (Ctrl+C = ficar no
   texto) e executa `pionix-session`.
   ttyAMA0 (serial): continua com login automático de `root` para manutenção.
4. `pionix-session` prepara o ambiente (XDG, idioma), gera a configuração do
   usuário (`pionix-config init`) e inicia `dbus-run-session labwc`. Se o labwc
   falhar em menos de 15 s, repete com `WLR_RENDERER=pixman`; se falhar de novo,
   mostra o registro e devolve o console de texto.
5. labwc lê `~/.config/labwc/autostart`: aplica a resolução salva, inicia
   `pionix-shell` e `pionix-idle`.

## Pionix Desktop

| Peça | Tecnologia | Função |
|---|---|---|
| labwc | C, wlroots, licença GPL-2.0 | compositor Wayland, janelas, decoração, atalhos, tema |
| pionix-shell | Python + GTK 3 + gtk-layer-shell | superfícies *layer-shell*: fundo (área de trabalho), topo (barra), sobreposição (menus e painéis); servidor de notificações D-Bus |
| pionix-toplevel | C (protocolo wlr-foreign-toplevel) | eventos de janelas em JSON; comandos ativar/minimizar/maximizar/fechar |
| pionix-idle | swayidle + wlr-randr | desligar a tela por inatividade |
| pionix-settings | Python + GTK 3 | nove categorias; grava `~/.config/pionix/settings.json` |
| pionix-config | Python | gera GTK `settings.ini`/`gtk.css`, labwc `rc.xml`/`menu.xml`/`environment`/`autostart`/tema, `.asoundrc`, `foot.ini`; recarrega o labwc |
| pionix-admin | shell POSIX via `sudo -n` | única porta para ações de root, com lista fechada de comandos e validação de argumentos; registro em `/var/log/pionix/admin.log` |
| pionix-xcompose | dados `nls/` do libX11 (MIT) | tabelas Compose em `/usr/share/X11/locale` para teclas mortas no terminal (xkbcommon) |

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
`dhcp-renew`, `bootcfg` (5 chaves HDMI fixas) e `export-logs`. Wi-Fi e Bluetooth
são controlados por D-Bus: a política do iwd libera o grupo `netdev` (o usuário
`pionix` faz parte dele) e a do BlueZ libera chamadas a `org.bluez` para todos
os usuários locais (padrão do BlueZ).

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
  board/<placa>/                config.txt, cmdline.txt, genimage, post-build/-image,
                                fragmentos de kernel e BusyBox, inittab
  board/common/users.table      usuário gráfico pionix
  board/common/art/             gerador dos cursores
  board/common/overlay/         scripts, apps Python, arte (SVG), configuração
scripts/                        check-deps, verify-image, qemu-boot-test,
                                qemu/ (kernel de teste virt + teste da interface)
docs/                           ARCHITECTURE, DESIGN, HARDWARE_TEST, design/
legal/                          manifesto de licenças dos componentes da imagem
```

## Testes em emulador

- `scripts/qemu-boot-test.py` (máquina `raspi3b`, kernel real da imagem): boot,
  console, teclado USB, expansão, persistência, desligamento, e o **retorno ao
  texto** quando não há GPU.
- `scripts/qemu/gui-test.py` (máquina `virt`, `virtio-gpu`): a raiz da imagem com
  um kernel de teste compilado da mesma fonte + virtio. Exercita a sessão gráfica
  completa com renderização por software (o QEMU não emula a VideoCore IV).

## Preparação para outras arquiteturas

- Cada alvo é `configs/pionix_<placa>_<arquitetura>_defconfig` + `board/<placa>/`;
  o overlay comum e todo o Pionix Desktop (Python/GTK, labwc) não dependem de
  arquitetura.
- O kernel ARM64 mantém `CONFIG_COMPAT` e páginas de 4 KiB, e a libc é glibc —
  pré-requisitos de futuras camadas Box86/Box64/Wine. **Nada disso está incluído**
  (aguardando autorização).
