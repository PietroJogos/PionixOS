# Relatório de build e testes — Pionix OS 0.0.2 Alpha

- **Data:** 2026-12-19 (UTC)
- **Alvo:** `rpi3bp_arm64` — Raspberry Pi 3 Model B+ (BCM2837B0), ARM64
- **Situação:** compilado e testado em emulador. **A interface gráfica não foi
  testada em um Raspberry Pi físico.** A versão 0.0.1 inicializou em um Pi 3 B+
  real, segundo o mantenedor; a 0.0.2 ainda não passou por esse teste.

Todas as evidências citadas estão em [tests/results/v0.0.2-alpha/](tests/results/v0.0.2-alpha/).
Nenhum resultado foi simulado: os números abaixo foram copiados dos logs dessa pasta.

## 1. Ambiente de build

| Item | Valor |
|---|---|
| Host | Windows 11 + WSL2, Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2 x86_64 |
| CPU / RAM do host | 12 threads / 15 GiB |
| GCC do host | 15.2.0 (Ubuntu 15.2.0-16ubuntu1) |
| Buildroot | 2026.02.3 LTS, commit `679b9ead7620bbf193620d1ebf56f53c1764d37a` (verificado pelo `build.sh`) |
| Toolchain | Bootlin aarch64 glibc stable 2025.08-1 (GCC 14.3.0, glibc 2.41) |
| Kernel | Linux 6.12.61 (fork raspberrypi/linux `21b410140c47`) + `linux-pionix.fragment` → `6.12.61-pionix` |
| Kernel de teste (só QEMU, fora da imagem) | mesmo código-fonte, `virt` + virtio-gpu/blk/input/net → `6.12.61-pionix-qemu` |

Principais componentes novos: labwc 0.9.8, wlroots 0.19.2, Mesa 26.0.1, GTK 3.24.51,
gtk-layer-shell 0.10.1, Python 3.14.5, PyGObject 3.54.5, librsvg 2.50.9,
foot 1.24.0, iwd 3.10, BlueZ 5.79, eudev 3.2.14, seatd 0.9.1, swayidle 1.9.1.
A lista completa está em [legal/manifest.csv](legal/manifest.csv) (80 pacotes).

## 2. Compilação

| Etapa | Resultado |
|---|---|
| Primeiro build completo (`./build.sh build`, com a GUI, downloads incluídos) | **OK**, exit 0, 87 min 45 s |
| Build final do zero em `/var/tmp/pionix-build` (downloads já verificados) | **OK**, exit 0, 72 min 53 s ([build-time.log](tests/results/v0.0.2-alpha/build-time.log)) |
| Recompilações incrementais (correções da seção 6) | OK, exit 0 |
| `./build.sh legal-info` | OK |

Durante o build, o tarball do fcft 3.3.2 baixado do codeberg.org tinha um hash
diferente do registrado no Buildroot. O Buildroot o rejeitou e usou a cópia do
espelho `sources.buildroot.net`, cujo SHA-256 confere com o registrado
Nenhum arquivo com hash divergente entrou na imagem.

Artefatos:

| Arquivo | Tamanho | SHA-256 |
|---|---|---|
| `PionixOS-0.0.2-Alpha-ARM64.img` | 1 614 807 040 B (1540 MiB) | `ab28400fc93480b6a0739b73cd853d0139ac4e8b8f1c1099e34d62f32befb6c5` |
| `PionixOS-0.0.2-Alpha-ARM64.img.xz` | 83 301 208 B (79 MiB) | `d1bc12d3c27a7e48488f1484487888d153fd445173542b5989dba687683bc2b6` |
| `PionixOS-0.0.2-Alpha-sources.tar` | ver `PionixOS-0.0.2-Alpha-sources.tar.sha256` | código-fonte GPL/LGPL + árvore do Pionix |

Composição: a partição raiz tem 297 MiB usados de 1280 MiB e cresce até o fim
do cartão no 1º boot. A partição de boot tem 31 MiB usados de 256 MiB.

## 3. Verificação offline da imagem — 156/156 PASS

`./build.sh verify` ([verify-image.log](tests/results/v0.0.2-alpha/verify-image.log)),
sem root e sem dispositivos de loop. São 156 verificações. Além das 88 da 0.0.1 (partições,
FAT32/EXT4 íntegros, firmware, `config.txt`, `cmdline.txt`, kernel, DTBs, scripts),
a 0.0.2 verifica:

- presença de labwc, foot, swayidle, wlr-randr, seatd, python3, `pionix-toplevel`,
  `pionix-admin`, todos os lançadores `pionix-*`, módulos do shell e das
  Configurações, typelibs `Gtk-3.0` e `GtkLayerShell-0.1`, cursores Pionix,
  ícones, papéis de parede, logotipo, layouts xkb, fuso `America/Sao_Paulo`,
  tabelas Compose (`/usr/share/X11/locale`);
- modos dos scripts (0755) e do `sudoers.d/pionix` (0440);
- usuário `pionix` (uid 1000, sem senha) nos grupos video, audio, input,
  render, netdev, plugdev e seat;
- kernel com `DRM_VC4`, `SND_BCM2835`, `BRCMFMAC`, `BT_HCIUART_BCM`,
  `USB_LAN78XX`, `CPU_FREQ`, `ARM_RASPBERRYPI_CPUFREQ`, `INPUT_EVDEV`;
- que a imagem não contém o nome do usuário nem o da máquina de build
(2 verificações). Separadamente, o `.img.xz`, o arquivo de fontes, o `manifest.csv`,
as evidências e o repositório também foram verificados com `grep`: 0 ocorrências.

## 4. Teste da interface gráfica em QEMU — 32/32 PASS

`scripts/qemu/gui-test.py` com QEMU 10.2.1, máquina `virt` (Cortex-A53, 4 núcleos,
1 GiB), virtio-gpu 1280×800, teclado e tablet virtio, rede de usuário, kernel de
teste ([gui-results.txt](tests/results/v0.0.2-alpha/gui-results.txt),
[transcrição](tests/results/v0.0.2-alpha/gui-transcript.txt),
[23 capturas](tests/results/v0.0.2-alpha/gui-shots/)). O mouse e o teclado são
acionados pelo QMP (cliques, arrastos, teclas reais) e o estado é conferido pela serial.

| # | Verificação | Resultado |
|---|---|---|
| 1-3 | Imagem preparada, tela inicial (11 s), shell root na serial | PASS |
| 4 | Pionix Desktop iniciou sozinho na tty1 | PASS — 27 s após ligar (emulado) |
| 5 | Renderizador: a GPU falha (o Mesa da imagem só tem vc4) e a sessão repete com pixman | PASS — `pixman` |
| 6-7 | labwc, pionix-shell, pionix-toplevel e swayidle rodando; compositor como `pionix`, não root | PASS |
| 8-12 | Capturas: área de trabalho, menu aberto pelo logotipo, busca "conf"; Enter na busca abre as Configurações | PASS |
| 13 | As 9 páginas das Configurações abertas numa única janela | PASS |
| 14-18 | Maximizar, restaurar, arrastar pela barra de título, minimizar, restaurar (wlr-foreign-toplevel) | PASS |
| 19 | Arquivos, Editor de texto e Terminal abertos | PASS |
| 20 | Terminal com o `foot.ini` gerado, sem erros de configuração ou de Compose | PASS |
| 21 | Teclado chega à janela do terminal em foco | PASS |
| 22 | Tecla morta do ABNT2 no terminal: til + a = "ã" | PASS |
| 23 | Notificação aceita pelo servidor do Pionix | PASS |
| 24 | Captura com tema claro, inglês e cor de destaque violeta | PASS |
| 25-28 | `pionix-admin` via sudo: muda o fuso, rejeita argumento inválido, `sudo` não permite mais nada, ações registradas | PASS |
| 29 | Ethernet por DHCP (udhcpc + resolvconf) | PASS |
| 30 | Nenhuma exceção Python nos logs da sessão | PASS |
| 31 | Nenhum Oops/BUG/panic | PASS |
| 32 | "Desligar" pedido pelo usuário gráfico desliga o sistema | PASS |

As capturas também mostram, sem verificação automática, o calendário, a central
de notificações, o menu de contexto da área de trabalho e o diálogo de desligar.

Memória medida ao fim do teste (`free -m`, sessão gráfica com renderização por
software e as janelas abertas durante o teste): **149 MiB usados** de 968 MiB,
727 MiB disponíveis.

## 5. Teste de boot no Raspberry Pi 3 emulado — 26/26 PASS

`./build.sh qemu-test` (QEMU `raspi3b`, 1 GiB, cópia da imagem ampliada para
2 GiB, teclado `usb-kbd`; [raspi3b-results.txt](tests/results/v0.0.2-alpha/raspi3b-results.txt)).
As 24 verificações da 0.0.1 continuam passando: tela inicial (41,6 s e 34,2 s),
terminal, expansão da raiz, framebuffer HDMI, teclado USB, `pionix-diag`
13 OK, scripts de init, reboot, persistência e poweroff. Duas verificações são novas:

- **Fallback sem GPU:** o QEMU `raspi3b` não emula a VC4. A sessão tentou a GPU
  (falhou após 20 s), depois o pixman (falhou após 11 s, sem dispositivo DRM) e
  voltou ao console de texto.
- **tty1 como `pionix`:** o shell da tty1 é do usuário gráfico, não root.

Memória no console de texto (`free -m`): 33 MiB usados de 918 MiB.

## 6. Problemas encontrados pelos testes e corrigidos

| # | Problema (evidência) | Correção |
|---|---|---|
| 1 | Sem papel de parede, ícones nem logotipo; `TypeError: Couldn't find foreign struct converter for 'cairo.Context'` no log | O Buildroot compila o PyGObject sem integração pycairo e o librsvg sem o carregador do GdkPixbuf. Agora todo SVG passa por `pionix/svg.py` (`Rsvg.Handle`) e fundos e cores vêm de CSS, sem desenho cairo em Python |
| 2 | Maximizar/minimizar pelo teste não achava a janela: o `app_id` era `pionix-settings` | `GLib.set_prgname("org.pionix.Settings")` etc.: `app_id` = id do `.desktop`, e a barra de tarefas mostra o ícone certo |
| 3 | Terminal não abria quando iniciado fora da pasta pessoal | aplicativos iniciados pelo shell rodam na pasta pessoal |
| 4 | Sem teclas mortas no terminal (`couldn't find a Compose file for locale "pt_BR.UTF-8"`) — acentos do ABNT2 não funcionavam | pacote `pionix-xcompose` (tabelas Compose do libX11, sem o libX11) e lista de locales ajustada: o *locale purge* do Buildroot apagava `/usr/share/X11/locale` |
| 5 | Terminal com fonte de 8 pt e cores próprias | `foot.ini` gerado pelas Configurações (fonte segue o tamanho do texto, cores do tema, título "Terminal") |
| 6 | Editor abria com o foco no botão "Novo": a barra de espaço apagava o texto | foco inicial no texto; botões não roubam o foco |
| 7 | Menu de contexto da área de trabalho não abria (a camada do papel de parede recebia o clique) | clique tratado na própria camada |
| 8 | Avisos de sintaxe obsoleta no `rc.xml` (labwc 0.9) | `<osd>` e `<range inner/outer>` |
| 9 | Fallback de renderização: no Pi emulado o labwc levou 22 s para falhar e o script, que usava "rodou mais de 15 s = sessão normal", não tentou o pixman; o teste passou por engano ao achar a palavra "pixman" na mensagem de ajuda do labwc | o `autostart` do labwc cria uma marca em `$XDG_RUNTIME_DIR`: sem a marca, a tentativa falhou e a próxima é feita. O teste agora exige as duas tentativas no log |
| 10 | Rótulos da área de trabalho ilegíveis no papel de parede claro | fundo translúcido escuro atrás do rótulo |
| 11 | Aplicativos abertos não mudavam de tema | `pionix/livetheme.py`: Arquivos e Editor seguem tema e cor de destaque na hora |
| 12 | Página Rede mostrava o erro bruto do D-Bus | mensagem em português indicando a exportação de logs |
| 13 | `sudoers.d/pionix` (0440) impedia a reconstrução incremental | o `post-build.sh` remove o arquivo antes de gravar |
| 14 | O teste digitava `>` e `/`, que não são qcodes válidos e estão em outra posição no ABNT2 | o teste usa só teclas na mesma posição nos dois layouts |
| 15 | O `grep` final de privacidade encontrou o caminho `/home/<usuário>/pionix-build` em 12 arquivos da imagem (panics do Rust no librsvg, `sysconfig` do Python, GTK, `loaders.cache`) e no `manifest.csv`. A 0.0.1 não tinha esse problema (0 ocorrências) | imagem reconstruída do zero em `PIONIX_BUILD_DIR=/var/tmp/pionix-build`. O `post-build.sh` neutraliza o campo `userbase` (`~/.local` do usuário de build) que o Python grava em `_sysconfig_vars_*.json`. O `verify-image.sh` agora falha se a imagem contiver o nome do usuário ou da máquina de build |

## 7. O que NÃO foi testado (limitações dos testes)

- **Hardware físico**: a 0.0.2 não foi testada em um Raspberry Pi 3 Model B+.
- **GPU real (VideoCore IV / Mesa vc4)**: no QEMU a sessão sempre usa o pixman. O
  desempenho e a estabilidade da aceleração no Pi são desconhecidos.
- **HDMI real**: EDID, resoluções e taxas, mudança de resolução com reversão,
  opções HDMI gravadas no `config.txt`. No `virt` só existe a saída virtual.
- **Áudio** (bcm2835 HDMI/P2): não há placa de som nos testes.
- **Wi-Fi e Bluetooth**: no kernel de teste os módulos de Bluetooth e de
  criptografia do iwd não existem, então iwd e bluetoothd não ficam em execução
  no QEMU. Na imagem do Pi os módulos e firmwares estão presentes (verificados
  offline), mas a conexão real não foi testada.
- **Mouse físico**: os testes usam um tablet virtio (coordenadas absolutas); um
  mouse USB relativo não foi exercitado.
- **Escala HiDPI acima de 100 %**: não testada; imagens ficam em 1x ampliado.
- **Tempos**: todos os tempos acima vêm da emulação TCG e não representam o Pi.

## 8. Como reproduzir

```bash
./build.sh                          # check, fetch, configure, build, package, verify
./build.sh qemu-test                # boot em QEMU raspi3b (26 verificações)
scripts/qemu/build-virt-kernel.sh   # kernel de teste virtio (fora da imagem)
python3 scripts/qemu/gui-test.py PionixOS-0.0.2-Alpha-ARM64.img \
    ~/pionix-build/qemu-kernel/Image logs/gui   # interface gráfica (32 verificações)
./build.sh legal-info               # licenças + PionixOS-0.0.2-Alpha-sources.tar
```

Teste no hardware real: [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
