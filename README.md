# Pionix OS

**Sistema operacional leve, com identidade própria, para Raspberry Pi — baseado no kernel Linux.**

> ⚠️ **0.0.4 Alpha — experimental.** Esta versão corrige o **áudio**, reduz o uso
> de **memória** do navegador e acrescenta **animações**, **Gerenciador de
> tarefas** e **Gerenciador de dispositivos**. A 0.0.3 foi usada pelo mantenedor
> num Raspberry Pi 4 físico (boot, desktop, navegador, YouTube e Wi-Fi
> funcionaram; áudio com problemas; ~1 GB de RAM no YouTube). **As mudanças da
> 0.0.4 foram testadas só em emulador (QEMU)**, ainda não em um Raspberry Pi
> físico. Veja o que foi testado em [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md),
> as medições em [docs/PERFORMANCE.md](docs/PERFORMANCE.md) e ajude com o roteiro
> de [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md). Não use para dados importantes.

## Novidades da 0.0.4

| | |
|---|---|
| **Áudio** | servidor de som (PulseAudio): saída P2 (3,5 mm), HDMI 1/2 e placas/fones USB detectados na hora, escolha de saída na barra e em Configurações, volume e mudo por saída, vários programas tocando ao mesmo tempo, som do navegador e do YouTube na saída escolhida |
| **Desempenho** | navegador com limite de memória por página, buffer de vídeo menor, H.264 preferido (VP9/AV1 exigiriam decodificação pela CPU), vídeo até 480p no Pi 3 B+ e 1080p no Pi 4, decodificação H.264 por hardware quando disponível, abas paradas suspensas; zram maior (zstd) no Pi 3 B+; proteção do desktop contra falta de memória; **modo leve** automático no Pi 3 B+ |
| **Animações** | abrir, fechar, minimizar, restaurar e maximizar janelas (módulo próprio do labwc), menus e barra com transições, sombras e transparência opcionais (Configurações → Personalização → Efeitos visuais) |
| **Gerenciador de tarefas** | processos com CPU, memória e zram por processo, finalizar tarefa (processos essenciais protegidos), desempenho de CPU, RAM, zram, GPU, temperatura, disco e rede (Ctrl+Shift+Esc) |
| **Gerenciador de dispositivos** | CPU, RAM, GPU, áudio, USB, Bluetooth, Wi-Fi, Ethernet, armazenamento, monitores, teclados, mouses e desconhecidos, com fabricante, ID de hardware, driver, estado e diagnóstico; atualiza ao conectar/remover |

## Novidades da 0.0.3

| | |
|---|---|
| **Raspberry Pi 4** | mesma imagem para Pi 3 B+ e Pi 4 / Pi 400: firmware e device trees de cada placa, GPU v3d, duas saídas micro-HDMI, boot por microSD ou USB. Corrige o Pi 4 que piscava o LED e perdia o sinal HDMI |
| **Pionix Browser** | navegador próprio sobre o WebKitGTK 2.52: sites reais com HTML5/CSS/JavaScript, HTTPS com validação de certificados, abas, pesquisa na barra de endereço, histórico, favoritos, downloads, tela cheia, janela privada, bloqueio de rastreadores, interface em português |
| **SSH e SFTP** | OpenSSH, desligado por padrão; ligue em Configurações → Rede → Acesso remoto |
| **USB** | pendrives e HDs montados sozinhos (FAT32, exFAT, NTFS, EXT4), botão Ejetar |
| **Memória** | swap comprimida (zram) e navegador econômico para o Pi 3 B+ com 1 GB |

Instalação passo a passo: **[INSTALL.md](INSTALL.md)**. Lista de mudanças:
[CHANGELOG.md](CHANGELOG.md).

## Pionix Desktop (desde a 0.0.2)

| | |
|---|---|
| **Área de trabalho** | papel de parede original, ícones, menu de contexto no botão direito |
| **Barra de tarefas** | logotipo (menu), pesquisa, janelas abertas, rede, volume, notificações, relógio e data |
| **Menu de aplicativos** | grade de apps, pesquisa de apps **e** de configurações, teclado (Super) |
| **Janelas** | mover, redimensionar, minimizar, maximizar, fechar, encaixar nas bordas, Alt+Tab |
| **Notificações** | avisos do sistema (rede, USB, temperatura, alimentação), central com "Não perturbe" |
| **Calendário** | clique no relógio |
| **Energia** | Desligar, Reiniciar, Sair da sessão (também Ctrl+Alt+Del) |
| **Configurações** | Sistema · Tela · Personalização · Dispositivos · Áudio · Rede · Idioma e região · Energia · Sobre |
| **Aplicativos** | Pionix Browser, Arquivos, Editor de texto, Terminal, Gerenciador de tarefas, Gerenciador de dispositivos, Monitor do sistema (terminal), Registros, Diagnóstico, Ajuda |
| **Idiomas** | Português (Brasil) e English |
| **Visual** | tema claro/escuro, 7 cores de destaque, 4 papéis de parede, ícones e cursores próprios |

Arquitetura leve e modular: compositor Wayland **labwc** (wlroots) + shell próprio
em Python/GTK 3 com **gtk-layer-shell**, renderização pela GPU VideoCore IV
(Mesa vc4) com reserva automática por software. Detalhes em
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); estudo de referências (GNOME, Xfce,
LXQt, Raspberry Pi OS, Windows) e identidade visual em [docs/DESIGN.md](docs/DESIGN.md).

## Hardware alvo

| Placa | SoC | Fonte | Vídeo |
|---|---|---|---|
| Raspberry Pi 3 Model B+ | BCM2837B0, 4× Cortex-A53 1,4 GHz, 1 GB, VideoCore IV (vc4) | 5,1 V / 2,5 A micro-USB | HDMI |
| Raspberry Pi 4 Model B (1–8 GB) / Pi 400 | BCM2711, 4× Cortex-A72 1,5–1,8 GHz, VideoCore VI (vc4 + v3d) | 5,1 V / 3 A USB-C | 2× micro-HDMI (use a HDMI0, ao lado do USB-C) |

Também: microSD de 8 GB ou mais (ou SSD/pendrive USB no Pi 4), monitor, teclado e
mouse USB. Outros modelos (Pi 3 B, Pi 5, Zero 2 W) não fazem parte desta versão.

## Download e gravação

1. Baixe `PionixOS-0.0.4-Alpha-ARM64.img.xz` e `SHA256SUMS.txt`.
2. Confira o SHA-256 (`sha256sum -c SHA256SUMS.txt --ignore-missing` ou
   `Get-FileHash` no PowerShell).
3. Grave no microSD com o **Raspberry Pi Imager** (*Use custom*) ou o **balenaEtcher**.
4. Conecte o monitor (no Pi 4: porta micro-HDMI **HDMI0**, ao lado do USB-C),
   teclado e mouse **antes** de ligar a fonte. O primeiro boot expande o cartão e
   leva mais tempo; a área de trabalho abre sozinha.

Detalhes, SSH sem monitor e solução de problemas em [INSTALL.md](INSTALL.md).

Para ficar no modo texto: Ctrl+C durante a contagem "iniciando a área de
trabalho", ou crie um arquivo vazio `pionix-nogui` na partição `PIONIXBOOT`.

## Atalhos

```
Super / logotipo        menu de aplicativos     Super+S   pesquisar
Super+Enter, Ctrl+Alt+T terminal                Super+E   arquivos
Super+I                 configurações           Super+N   notificações
Super+X, Ctrl+Alt+Del   desligar / reiniciar    Alt+F4    fechar janela
Super+W                 Pionix Browser          Ctrl+Shift+Esc  gerenciador de tarefas
Super+↑ / ↓ / ← / →     maximizar / minimizar / encaixar à esquerda / à direita
```

No terminal: `pionix-help`, `pionix-info`, `pionix-diag`.

## Compilar a partir do código-fonte

Requisitos: Linux x86-64 (Debian/Ubuntu ou WSL2), ~60 GB livres, 16 GB de RAM
recomendados (o WebKitGTK usa até ~3,7 GB por compilação; com menos memória o
build usa menos processos e demora mais: várias horas), internet. O build **não** precisa de root e **não** grava em discos.

```bash
git clone https://github.com/PietroJogos/PionixOS.git
cd PionixOS
./build.sh check        # verifica dependências e indica o que instalar
./build.sh              # fetch + configure + build + package + verify
./build.sh qemu-test    # opcional: boot automatizado em QEMU raspi3b
PIONIX_QEMU_MACHINE=raspi4b ./build.sh qemu-test   # o mesmo na máquina raspi4b
```

A pasta de trabalho padrão é `~/pionix-build`. Os compiladores gravam caminhos
de build em alguns binários (Rust, Python, GTK), então uma imagem construída em
`/home/<usuário>/...` contém o nome do usuário. O `./build.sh verify` acusa isso.
Para gerar uma imagem para distribuir, use uma pasta neutra:
`PIONIX_BUILD_DIR=/var/tmp/pionix-build ./build.sh`. Observação: em sistemas
com systemd, o `/var/tmp` é limpo depois de 30 dias sem uso, então nesse caso o
build seguinte pode começar do zero.

Dependências (Debian/Ubuntu):

```bash
sudo apt-get install -y build-essential git rsync cpio unzip bc wget file \
  python3 xz-utils bzip2 fdisk mtools e2fsprogs qemu-system-arm
```

Testes de desenvolvimento no emulador, com um comando (no Windows, pelo WSL;
os logs e um resumo ficam em `<pasta de build>/logs/dev-tests-<data>/`):

```powershell
.\dev-tests.bat quick     # verificação da imagem + boot raspi3b/raspi4b (~25 min)
.\dev-tests.bat           # tudo: + interface, navegador, som, SSH, USB e memória (~1h30)
.\dev-tests.bat gui       # ou só um: verify, boot, gui, mem
```

No Linux: `scripts/dev-tests.sh [all|quick|verify|boot|gui|mem] [imagem.img]`.
Os testes iniciam uma cópia temporária da imagem e não gravam em discos.

Cada teste também pode ser chamado direto. Teste da interface em QEMU:

```bash
scripts/qemu/build-virt-kernel.sh   # kernel de teste com virtio-gpu
python3 scripts/qemu/gui-test.py PionixOS-0.0.4-Alpha-ARM64.img \
    ~/pionix-build/qemu-kernel/Image logs/gui
python3 scripts/qemu/mem-test.py PionixOS-0.0.4-Alpha-ARM64.img \
    ~/pionix-build/qemu-kernel/Image logs/mem/v004-1G 1G   # medição de memória
```

## Limitações conhecidas

- **Nada desta versão foi testado em um Raspberry Pi físico.** A correção do
  Pi 4 se baseia na causa encontrada nos arquivos de boot e foi conferida em
  emulador (QEMU `raspi4b`), que não emula o bootloader EEPROM, a GPU nem o
  HDMI do Pi 4. No emulador não há VideoCore: a aceleração (Mesa vc4/v3d), a
  saída HDMI real, o áudio, o Wi-Fi e o Bluetooth **não** foram validados. Se a
  GPU falhar, a sessão usa renderização por software (mais lenta); se também
  falhar, volta ao modo texto. Veja [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).
- **Pionix Browser no Pi 3 B+ (1 GB):** sites leves e médios devem funcionar;
  sites pesados (redes sociais, mapas, editores on-line, vídeo em alta
  resolução) podem ficar lentos ou ter abas encerradas por falta de memória. O
  vídeo é oferecido até 480p no Pi 3 B+ e até 1080p no Pi 4; a decodificação
  H.264 pela VideoCore (`v4l2h264dec`) só é usada se o kernel expuser
  `/dev/video10`, o que ainda não foi conferido em hardware. Sem ela, o vídeo é
  decodificado pela CPU. Nenhuma dessas resoluções foi medida em um Pi físico.
- **YouTube no emulador:** nas últimas horas de teste o vídeo ficou parado em
  0:00 no QEMU **também na 0.0.3**, que antes tocava ali; por isso a reprodução
  no emulador não serve para comparar as versões (ver
  [docs/PERFORMANCE.md](docs/PERFORMANCE.md)). No Pi 4 físico a 0.0.3 tocava.
  Sem extensões, sem sincronização de conta e sem DRM (Netflix e similares não
  tocam). A aparência das páginas no hardware real ainda não foi conferida.
- Fontes: só DejaVu e Liberation (latim, grego, cirílico, árabe, hebraico).
  **Textos em chinês, japonês e coreano aparecem como quadrados**, e emojis
  coloridos não aparecem: as fontes CJK/emoji ocupariam dezenas de MB.
- Com até 2 GB de RAM (Pi 3 B+, Pi 4 de 1 ou 2 GB) o navegador usa o modo
  econômico; com 4 GB ou mais, o modo normal (processos web separados, cache
  maior, composição pela GPU). Dá para escolher em Preferências do navegador.
- Não há loja de aplicativos nem atualizações automáticas: atualizar é gravar a
  imagem nova (os dados do cartão são apagados).
- SSH: só autenticação por senha ou chave do usuário `pionix`; o firewall não
  existe nesta versão: ligue o SSH apenas em redes confiáveis.
- Wi-Fi: redes abertas e WPA/WPA2/WPA3-Personal; **WPA-Enterprise (802.1X) não
  suportado**. Bluetooth (BCM4345C0, firmware `.hcd` incluído)
  e Wi-Fi não foram testados em hardware real.
- Áudio (0.0.4): PulseAudio por usuário; Bluetooth de áudio (fones A2DP) **não**
  é suportado nesta versão. A saída P2 do Raspberry Pi é analógica por PWM, com
  qualidade limitada pelo hardware. Áudio do Pi (P2 e HDMI) não testado em
  hardware real nesta versão; no emulador foi testada uma placa de som USB.
- Sem suspensão/hibernação (o Raspberry Pi não suporta); "Desligar" para o sistema,
  e a fonte deve ser retirada depois que o LED verde parar.
- O usuário gráfico `pionix` não tem senha até você definir uma (ao ligar o
  SSH). O login é automático no HDMI. A serial (ttyAMA0) continua com `root` sem
  senha. Qualquer pessoa com acesso físico tem controle total.
- A Lixeira não existe: excluir em Arquivos é definitivo (com confirmação).
- Configurações de HDMI do firmware valem só após reiniciar.
- Escala de interface acima de 100 %: imagens (ícones, papel de parede) são
  desenhadas em 1x e ampliadas, ficando menos nítidas (o PyGObject do Buildroot
  não tem a integração pycairo necessária para HiDPI).
- Aplicativos GTK de terceiros já abertos só mudam de tema claro/escuro quando
  são reabertos; os aplicativos do Pionix mudam na hora.
- No emulador, iwd (Wi-Fi) e bluetoothd não ficam em execução, porque o kernel de
  teste não tem os módulos de Bluetooth e de criptografia que eles usam; a
  página Rede mostra "serviço indisponível". No Pi esses módulos estão na imagem,
  mas o funcionamento não foi verificado.
- Compatibilidade com aplicativos Windows (Wine/Box86/Box64) **não** faz parte
  desta versão.

## Roteiro

| Versão | Escopo | Estado |
|---|---|---|
| 0.0.1 Alpha | Base ARM64, boot, terminal, teclado USB, HDMI, logs | publicada; boot confirmado em hardware |
| 0.0.2 Alpha | Pionix Desktop, Configurações, apps básicos, identidade visual | publicada; teste em hardware pendente |
| 0.0.3 Alpha | Raspberry Pi 4, Pionix Browser, SSH/SFTP, montagem USB, zram | publicada; usada em um Pi 4 físico pelo mantenedor (áudio com problemas, ~1 GB de RAM no YouTube) |
| 0.0.4 Alpha | Áudio (PulseAudio), memória e navegador, animações, Gerenciador de tarefas e de dispositivos | **esta versão** (testada em emulador; hardware pendente) |
| futuras | Executáveis Windows via Wine + Box86/Box64 | aguardando autorização |

## Licenças

Arquivos originais do Pionix OS (código, logotipo, ícones, cursores, papéis de
parede): [MIT](LICENSE). Componentes de terceiros (Linux, BusyBox, glibc, labwc,
wlroots, GTK, Mesa, WebKitGTK, GStreamer, FFmpeg, OpenSSH, Python, iwd, BlueZ,
firmware Raspberry Pi e outros) mantêm
suas licenças — ver [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) e [legal/](legal/).
O Pionix OS não contém nenhum componente, código ou recurso gráfico do Windows
nem de outros sistemas proprietários.
