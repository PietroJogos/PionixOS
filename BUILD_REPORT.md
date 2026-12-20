# Relatório de build e testes — Pionix OS 0.0.3 Alpha

- **Data:** 2026-12-20 (UTC)
- **Alvo:** `rpi_arm64`: Raspberry Pi 3 Model B+ (BCM2837B0) e Raspberry Pi 4
  Model B (BCM2711), ARM64, uma única imagem para as duas placas
- **Situação:** compilado e testado em emulador. **Nada desta versão foi testado
  em um Raspberry Pi físico**, nem no Pi 3 B+ nem no Pi 4.

As evidências citadas estão em [tests/results/v0.0.3-alpha/](tests/results/v0.0.3-alpha/).
Nenhum resultado foi simulado: os números abaixo foram copiados dos logs dessa
pasta. O que cada teste cobre e o que depende do hardware está em
[docs/COMPATIBILITY.md](docs/COMPATIBILITY.md). O relatório da 0.0.2 continua no
histórico do Git e na página da versão 0.0.2 no GitHub.

## 1. Ambiente de build

| Item | Valor |
|---|---|
| Host | Windows 11 + WSL2, Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2 x86_64 |
| CPU / RAM do WSL | 12 threads / 15 GiB |
| GCC do host | 15.2.0 (Ubuntu 15.2.0-16ubuntu1) |
| Buildroot | 2026.02.3 LTS, commit `679b9ead7620bbf193620d1ebf56f53c1764d37a` (verificado pelo `build.sh`) |
| Toolchain | Bootlin aarch64 glibc stable 2025.08-1 (GCC 14.3.0, glibc 2.41) |
| Kernel | Linux 6.12.61 (fork raspberrypi/linux) + `linux-pionix.fragment` → `6.12.61-pionix` |
| Kernel de teste (só QEMU, fora da imagem) | mesmo código-fonte, `virt` + virtio → `6.12.61-pionix-qemu` |
| Pasta de build | `PIONIX_BUILD_DIR=/var/tmp/pionix-build` |

Componentes novos: WebKitGTK 2.52.3 (API WebKit2 4.1, GTK 3), libsoup 3.6.6,
glib-networking 2.76.0 + GnuTLS 3.8.13, GStreamer 1.24.13 (base, good, bad,
libav), FFmpeg 6.1.5 (LGPL), bubblewrap 0.11.2, xdg-dbus-proxy 0.1.7,
libseccomp 2.6.0, OpenSSH 10.2p1, OpenSSL 3.6.2, Mesa 26.0.1 com vc4, v3d e
softpipe. Lista completa: [legal/manifest.csv](legal/manifest.csv) (117 pacotes).

## 2. Compilação

| Etapa | Resultado |
|---|---|
| Build completo com o WebKitGTK | **OK**, cerca de 116 min. A primeira tentativa foi interrompida pelo *OOM killer* (6 compilações paralelas do WebKit, ~3,6 GB cada); o `build.sh` passou a usar 1 compilação do WebKit para cada 4 GB de RAM (`PIONIX_WEBKIT_JOBS`) e o build foi retomado |
| Recompilações incrementais (correções da seção 6) | OK, exit 0 (build final: 55 s) |
| `./build.sh legal-info` | OK |

Artefatos:

| Arquivo | Tamanho | SHA-256 |
|---|---|---|
| `PionixOS-0.0.3-Alpha-ARM64.img` | 1 614 807 040 B (1540 MiB) | `f68f3257896acfd4668ad1ad1feb81b8539efc2ec244cd2808fcf92244f0c3c5` |
| `PionixOS-0.0.3-Alpha-ARM64.img.xz` | 146 282 648 B (140 MiB) | `5cf405cf591d4678518631078bfb998396c6a140b787e38cfc54f2578fd1176f` |
| `PionixOS-0.0.3-Alpha-all-sources.tar` | 755 128 320 B (721 MiB) | `3bf49883c87248c092f3145bc39c9767d81164c1f6dcd16f4424989ac1264e04` |

O arquivo de fontes contém o manifesto, os textos de licença, o código-fonte de
todos os pacotes da imagem e a árvore do Pionix (`pionix-tree/`); ficam de fora
só os binários sem fonte (firmwares e a toolchain pré-compilada, ver
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

## 3. Verificação offline da imagem — 229/229 PASS

`./build.sh verify` ([verify-image.log](tests/results/v0.0.3-alpha/verify-image.log)),
sem root e sem dispositivos de loop. Além das verificações da 0.0.2, a 0.0.3
confere:

- firmware e device trees do Pi 4 (`start4.elf`, `fixup4.dat`,
  `bcm2711-rpi-4-b/400/cm4.dtb`, `vc4-kms-v3d-pi4`), `config.txt` sem
  `start_file`/`fixup_file` e com a seção `[pi4]`;
- opções do kernel para o BCM2711 (PCIe, xHCI, GENET, emmc2, V3D), zram,
  namespaces e seccomp (para o bubblewrap), USB storage, exFAT/NTFS;
- raiz por `PARTUUID=50494f4e-02` e assinatura de disco fixa;
- navegador: WebKitGTK, processos `WebKitWebProcess`/`WebKitNetworkProcess`,
  bubblewrap, xdg-dbus-proxy, GStreamer e plugins, certificados de CA;
- Mesa: `dri_gbm.so` e os drivers vc4, v3d e softpipe dentro do `libgallium`;
- SSH: `sshd`, `sftp-server`, `sshd_config` sem login de root, nenhuma chave de
  host na imagem (são geradas no aparelho), `S50sshd` desligado por padrão;
- senha de root bloqueada; `/etc/motd` com a versão certa;
- privacidade: nenhum nome de usuário ou de máquina do build na imagem.

## 4. Teste da interface gráfica em QEMU — 62/62 PASS

`scripts/qemu/gui-test.py` na máquina `virt` (GPU virtio, renderização por
software, rede do QEMU com internet real). Resultados:
[gui-results.txt](tests/results/v0.0.3-alpha/gui-results.txt), transcrição e
32 capturas em [gui-shots/](tests/results/v0.0.3-alpha/gui-shots/).

Além do que a 0.0.2 testava (sessão, menu, Configurações, janelas, teclado
ABNT2, notificações, tema, idioma, desligamento), a 0.0.3 testa:

- **Pionix Browser em sites reais:** `example.com` digitado vira
  `https://example.com/` com o certificado validado; `expired`, `self-signed` e
  `wrong.host.badssl.com` recusados com a página "Conexão não segura"; página
  HTML5 local (ES2022, CSS grid, canvas, localStorage, WebAssembly, fetch);
  MP4/WebM anunciados como suportados; download de 3 MiB com SHA-256 conferido;
  pesquisa no DuckDuckGo; Ctrl+D (favorito) e F11 (tela cheia); janela privada
  fora do histórico; abas num único processo web (modo econômico);
- **isolamento:** o processo web roda em namespaces user/pid/net/mnt próprios
  (diferentes dos do navegador) com `Seccomp: 2`;
- **USB:** pendrive FAT32 conectado com o sistema ligado é montado em
  `/media/PIONIXUSB` (`nosuid,nodev`, dono `pionix`), aparece em Arquivos e é
  ejetado;
- **SSH/SFTP:** desligado por padrão; senha definida e SSH ligado pelas
  Configurações; impressão digital da chave conferida; login por senha e por
  chave; senha errada e root recusados; envio e recebimento por SFTP.

Memória medida durante o teste (emulador com 2 GB, `ps`): processo do navegador
326 MB de RSS (Python + GTK + WebKit), processo web da janela normal 230 MB,
processo de rede 72 MB. Esses números vêm da emulação e não substituem uma
medição no Pi.

## 5. Teste de boot nos Raspberry Pi emulados

`./build.sh qemu-test` com `PIONIX_QEMU_MACHINE=raspi3b` e `raspi4b` (kernel e
DTB da imagem, cartão de 2 GiB, dois boots com reinício e desligamento).

| Máquina | Imagem final | Todas as execuções do dia |
|---|---|---|
| `raspi3b` (DTB `bcm2710-rpi-3-b-plus`) | **28/28 PASS** | 5 de 6 aprovadas; a 1ª falhou (ver abaixo) |
| `raspi4b` (DTB `bcm2711-rpi-4-b`) | **26/26 PASS** | 4 de 4 aprovadas |

Resultados, registros seriais e telas: `raspi3b-*` e `raspi4b-*` em
[tests/results/v0.0.3-alpha/](tests/results/v0.0.3-alpha/);
[boot-test-history.txt](tests/results/v0.0.3-alpha/boot-test-history.txt) tem
todas as execuções do dia, inclusive a que falhou (na primeira execução
`raspi3b`, nada apareceu no console serial em 420 s; a causa não foi
encontrada). O QEMU `raspi4b` não emula USB, rede, HDMI nem o bootloader
EEPROM: ali só o boot do kernel com o DTB do Pi 4 é testado.

## 6. Problemas encontrados pelos testes e corrigidos

| # | Problema (evidência) | Correção |
|---|---|---|
| 1 | Build interrompido: o *OOM killer* matou o `cc1plus` (3,6 GB) com 6 compilações paralelas do WebKit | 1 compilação do WebKit a cada 4 GB de RAM, ajustável por `PIONIX_WEBKIT_JOBS` |
| 2 | `verify`: root com senha vazia (`root::`) desde a 0.0.1; com SSH, `su` sem senha viraria risco | senha de root bloqueada no `post-build.sh` e verificada |
| 3 | `verify`: `/usr/lib/dri/*_dri.so` não existe | o Mesa 26 junta os drivers no `libgallium`; a verificação passou a procurar o `dri_gbm.so` e os drivers dentro do `libgallium` |
| 4 | `motd` dizia "0.0.1"; shell, notificações e Sobre diziam "0.0.2" | versão lida de `/etc/pionix-release`; `motd` gerado no build |
| 5 | Navegador na imagem: o processo web abortava (`Could not create surfaceless EGL display`): no QEMU não há vc4/v3d | Mesa softpipe como renderizador de software; a sessão escolhe pixman quando não há GPU vc4/v3d |
| 6 | Em seguida: `Couldn't open libGL.so.1` (o GTK 3 tentava OpenGL de desktop) | `GDK_GL=gles` na sessão e no navegador |
| 7 | Isolamento do processo web **desligado**: namespaces iguais aos do navegador, `Seccomp: 0` | na API WebKit2 4.1 o sandbox precisa ser ativado (`set_sandbox_enabled`); o navegador o ativa, libera só Downloads e `/media` (leitura) e mostra o estado em Sobre |
| 8 | Ctrl+D e F11 falhavam no teste: a janela Downloads tem o mesmo `app_id` e recebia as teclas | o teste escolhe a janela principal pelo título |
| 9 | Páginas de erro entravam no histórico | marcação em duas etapas da carga da página de erro |
| 10 | Título da janela "Pionix Browser — Pionix Browser" | título corrigido |
| 11 | Recusa de certificado às vezes chegava como "Operation was cancelled" (2 de 6 cargas no emulador) e mostrava um erro genérico | o navegador repete a carga uma vez (no máximo a cada 30 s por endereço); teste seguinte: 6 de 6 páginas de certificado corretas |
| 12 | Ícones das páginas de erro como quadrados (o 🔒 não existe nas fontes da imagem) | ícones em SVG embutido |
| 13 | A chave SSH descartável do teste levava como comentário o `usuário@máquina` do host, que apareceu nos logs | o teste usa o comentário `pionix-test` |
| 14 | Arquivo de fontes com `__pycache__` do ambiente de desenvolvimento | excluídos no `build.sh` |

## 7. O que NÃO foi testado (limitações dos testes)

- **Hardware físico:** nenhum Raspberry Pi. Em especial, a correção do Pi 4
  (firmware `start4.elf`, HDMI, resolução automática) só será confirmada no
  aparelho: siga [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
- **GPU real** (VideoCore IV/VI, Mesa vc4/v3d), **HDMI real** (EDID, duas
  saídas micro-HDMI do Pi 4), **áudio**, **Wi-Fi**, **Bluetooth**, **Ethernet do
  Pi 4** (GENET) e **USB do Pi 4** (VL805/xHCI por PCIe).
- **Desempenho:** todos os tempos vêm da emulação TCG. O desempenho do
  navegador com 1 GB de RAM e a reprodução de vídeo não foram medidos.
- **Pendrives exFAT, NTFS e EXT4:** suporte conferido na imagem, montagem real
  testada só com FAT32.
- **SSH sem monitor** (`ssh` + `userconf.txt` na partição de boot): implementado,
  não testado.
- **Fontes:** a imagem não tem fontes CJK nem emoji; textos em chinês, japonês e
  coreano aparecem como quadrados.

## 8. Como reproduzir

```bash
./build.sh                                          # check, fetch, configure, build, package, verify
./build.sh qemu-test                                # boot em QEMU raspi3b
PIONIX_QEMU_MACHINE=raspi4b ./build.sh qemu-test    # boot em QEMU raspi4b
scripts/qemu/build-virt-kernel.sh                   # kernel de teste virtio (fora da imagem)
python3 scripts/qemu/gui-test.py PionixOS-0.0.3-Alpha-ARM64.img \
    /var/tmp/pionix-build/qemu-kernel/Image logs/gui    # interface, navegador, USB, SSH
./build.sh legal-info                               # licenças + PionixOS-0.0.3-Alpha-all-sources.tar
```

Com pouco espaço no disco do repositório, `PIONIX_OUT_DIR=<pasta>` grava a
imagem e o arquivo de fontes em outra pasta.

Teste no hardware real: [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
