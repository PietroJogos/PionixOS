# Pionix OS

**Sistema operacional leve, com identidade própria, para Raspberry Pi — baseado no kernel Linux.**

> ⚠️ **0.0.2 Alpha — experimental.** Primeira versão com interface gráfica.
> A versão 0.0.1 (modo texto) inicializou em um Raspberry Pi 3 Model B+ físico
> (relato do mantenedor). A **interface gráfica desta versão foi testada apenas em
> emulador** (QEMU, GPU virtual, renderização por software): o primeiro teste em
> hardware real está descrito em [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
> Não use para dados importantes.

## O que há de novo: Pionix Desktop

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
| **Aplicativos** | Arquivos, Editor de texto, Terminal, Monitor do sistema, Registros, Diagnóstico, Ajuda |
| **Idiomas** | Português (Brasil) e English |
| **Visual** | tema claro/escuro, 7 cores de destaque, 4 papéis de parede, ícones e cursores próprios |

Arquitetura leve e modular: compositor Wayland **labwc** (wlroots) + shell próprio
em Python/GTK 3 com **gtk-layer-shell**, renderização pela GPU VideoCore IV
(Mesa vc4) com reserva automática por software. Detalhes em
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); estudo de referências (GNOME, Xfce,
LXQt, Raspberry Pi OS, Windows) e identidade visual em [docs/DESIGN.md](docs/DESIGN.md).

## Hardware alvo

Raspberry Pi 3 Model B+ (BCM2837B0, 4× Cortex-A53 1,4 GHz, 1 GB RAM, VideoCore IV),
microSD (testado para 64 GB), monitor HDMI, teclado e mouse USB, fonte 5,1 V / 2,5 A.

## Download e gravação

1. Baixe `PionixOS-0.0.2-Alpha-ARM64.img.xz` e `SHA256SUMS.txt`.
2. Confira o SHA-256 (`sha256sum -c SHA256SUMS.txt --ignore-missing` ou
   `Get-FileHash` no PowerShell).
3. Grave no microSD com o **Raspberry Pi Imager** (*Use custom*) ou o **balenaEtcher**.
4. Conecte HDMI, teclado e mouse **antes** de ligar a fonte. O primeiro boot
   expande o cartão e leva mais tempo; a área de trabalho abre sozinha.

Para ficar no modo texto: Ctrl+C durante a contagem "iniciando a área de
trabalho", ou crie um arquivo vazio `pionix-nogui` na partição `PIONIXBOOT`.

## Atalhos

```
Super / logotipo        menu de aplicativos     Super+S   pesquisar
Super+Enter, Ctrl+Alt+T terminal                Super+E   arquivos
Super+I                 configurações           Super+N   notificações
Super+X, Ctrl+Alt+Del   desligar / reiniciar    Alt+F4    fechar janela
Super+↑ / ↓ / ← / →     maximizar / minimizar / encaixar à esquerda / à direita
```

No terminal: `pionix-help`, `pionix-info`, `pionix-diag`.

## Compilar a partir do código-fonte

Requisitos: Linux x86-64 (Debian/Ubuntu ou WSL2), ~40 GB livres, 8 GB de RAM
recomendados, internet. O build **não** precisa de root e **não** grava em discos.

```bash
git clone https://github.com/PietroJogos/PionixOS.git
cd PionixOS
./build.sh check        # verifica dependências e indica o que instalar
./build.sh              # fetch + configure + build + package + verify
./build.sh qemu-test    # opcional: boot automatizado em QEMU raspi3b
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

Teste da interface em QEMU (opcional):

```bash
scripts/qemu/build-virt-kernel.sh   # kernel de teste com virtio-gpu
python3 scripts/qemu/gui-test.py PionixOS-0.0.2-Alpha-ARM64.img \
    ~/pionix-build/qemu-kernel/Image logs/gui
```

## Limitações conhecidas

- **Interface gráfica não testada em hardware físico.** No emulador não há
  VideoCore IV: a aceleração (Mesa vc4/KMS), a saída HDMI real, o áudio, o Wi-Fi e
  o Bluetooth **não** foram validados. Se a GPU falhar, a sessão usa renderização
  por software (mais lenta); se também falhar, volta ao modo texto.
- Desempenho esperado no Pi 3 B+: adequado para os apps do Pionix; aplicativos
  pesados não estão incluídos. Não há navegador web, loja de apps nem atualizações.
- Wi-Fi: redes abertas e WPA/WPA2/WPA3-Personal; **WPA-Enterprise (802.1X) não
  suportado**. Bluetooth (BCM4345C0, firmware `.hcd` incluído)
  e Wi-Fi não foram testados em hardware real.
- Áudio só via ALSA (sem PulseAudio/PipeWire); um aplicativo por vez na saída.
- Sem suspensão/hibernação (o Pi 3 B+ não suporta); "Desligar" para o sistema,
  e a fonte deve ser retirada depois que o LED verde parar.
- O usuário gráfico `pionix` não tem senha (login automático). A serial
  (ttyAMA0) continua com `root` sem senha. Qualquer pessoa com acesso físico tem
  controle total. Não exponha o dispositivo a redes não confiáveis.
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
| 0.0.2 Alpha | Pionix Desktop, Configurações, apps básicos, identidade visual | **esta versão** (teste em hardware pendente) |
| futuras | Executáveis Windows via Wine + Box86/Box64 | aguardando autorização |

## Licenças

Arquivos originais do Pionix OS (código, logotipo, ícones, cursores, papéis de
parede): [MIT](LICENSE). Componentes de terceiros (Linux, BusyBox, glibc, labwc,
wlroots, GTK, Mesa, Python, iwd, BlueZ, firmware Raspberry Pi e outros) mantêm
suas licenças — ver [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) e [legal/](legal/).
O Pionix OS não contém nenhum componente, código ou recurso gráfico do Windows
nem de outros sistemas proprietários.
