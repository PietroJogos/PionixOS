# Relatório de compatibilidade — Pionix OS 0.0.4 Alpha

Data: 2026-12-21. Imagem: `PionixOS-0.0.4-Alpha-ARM64.img.xz` (SHA-256 em
`SHA256SUMS.txt`). O relatório da 0.0.3 está em
[tests/results/v0.0.3-alpha/COMPATIBILITY-0.0.3.md](../tests/results/v0.0.3-alpha/COMPATIBILITY-0.0.3.md).

> **Resumo honesto:** a 0.0.3 foi usada pelo mantenedor em um **Raspberry Pi 4
> físico**: boot, área de trabalho, navegador, YouTube e Wi-Fi funcionaram; o
> áudio teve problemas e o navegador chegou a cerca de 1 GB de RAM no YouTube
> (relato do mantenedor, sem registros anexados). **Nenhuma mudança da 0.0.4 foi
> testada em hardware físico.** O que está marcado como "testado" foi
> verificado em **emulador (QEMU 10.2)** ou na **imagem gerada** (inspeção
> offline). O roteiro para o hardware está em [HARDWARE_TEST.md](HARDWARE_TEST.md).

## Legenda

| Marca | Significado |
|---|---|
| ✅ testado | verificado automaticamente, com registro (ver "Evidências") |
| 🟡 parcial | parte verificada; o resto depende do hardware |
| ⬜ não testado | implementado, mas só pode ser verificado no Raspberry Pi |
| ❌ falhou | testado e não funcionou (o motivo está na linha) |

## Placas

| Placa | Estado nesta versão |
|---|---|
| Raspberry Pi 3 Model B+ | suportada; 0.0.1 iniciou em hardware real (relato do mantenedor); 0.0.2 a 0.0.4 testadas só em emulador |
| Raspberry Pi 4 Model B (1–8 GB) | suportada; 0.0.3 usada em hardware real (relato acima); 0.0.4 testada só em emulador |
| Raspberry Pi 400, Compute Module 4 | DTB incluído; não testados |
| Pi 3 B, Pi 3 A+, Pi 5, Zero 2 W | fora do escopo |

## Regressões (o que já funcionava na 0.0.3)

| Item | Situação |
|---|---|
| Boot nos Raspberry Pi emulados (kernel e DTB reais da imagem) | ✅ QEMU `raspi3b` 28/28, `raspi4b` 26/26 |
| Arquivos de boot do Pi 3 B+ e do Pi 4, kernel, Wi-Fi (brcmfmac + firmware, iwd), Bluetooth, Ethernet, USB, HDMI (`config.txt`) | ✅ `verify-image.sh` (264/264); **o Wi-Fi não foi modificado** nesta versão |
| Área de trabalho, Configurações, janelas, teclado ABNT2, notificações, tema e idioma | ✅ QEMU `virt` |
| Pionix Browser: HTTPS com validação, certificados inválidos recusados, HTML5, download, pesquisa, favoritos, tela cheia, janela privada, isolamento (bubblewrap + seccomp) | ✅ QEMU `virt` |
| SSH/SFTP, pendrive USB com montagem e ejeção | ✅ QEMU `virt` |

## Áudio

| Item | Situação |
|---|---|
| PulseAudio iniciado com a sessão do usuário `pionix` | ✅ QEMU |
| Placa de som USB detectada como saída, uma única vez | ✅ QEMU (`usb-audio` emulada). Um erro que listava cada placa duas vezes foi encontrado pelo teste e corrigido |
| Volume (40 %), mudo e volta do mudo por `pionix-volume` | ✅ QEMU |
| Som de teste, programa ALSA (`aplay`) passando pelo servidor de som | ✅ QEMU |
| Som chega à placa | ✅ QEMU: a saída da placa emulada foi gravada num WAV no host, com trechos de som (não silêncio) |
| Página web com `<audio>` tocando pelo servidor de som | ✅ QEMU, saída não pausada no servidor de som (a reprodução automática com som é bloqueada sem um gesto do usuário, como em outros navegadores; o teste clica em "Tocar") |
| Gerenciador de dispositivos mostra a placa USB em Áudio | ✅ QEMU |
| Saída P2 (3,5 mm, `bcm2835`), HDMI 1/2 (`vc4-hdmi`), escolha entre elas, YouTube com som no Pi | ⬜ precisa de hardware (o QEMU não emula o áudio do Pi). Módulos do kernel e `dtparam=audio=on` conferidos na imagem |
| Fone/placa USB conectado com o sistema ligado vira a saída padrão | 🟡 módulo `switch-on-connect` carregado (QEMU); troca ao conectar ⬜ |
| Fones Bluetooth (A2DP) | não suportado nesta versão |

## Animações e efeitos

| Item | Situação |
|---|---|
| labwc compilado com o módulo de animações | ✅ `verify-image.sh` |
| Abrir, fechar, minimizar, restaurar e maximizar animados | ✅ QEMU: registro do compositor com cada animação e 3–9 quadros desenhados em cada uma, com renderização por software |
| Perfil automático: sem GPU → animações desligadas | ✅ QEMU (sem GPU VideoCore) e teste no host |
| Perfil leve no Pi 3 B+, completo no Pi 4 com GPU v3d; fluidez real | ⬜ precisa de hardware |
| Sombras e transparência | 🟡 configuração gerada (teste no host); aparência no Pi ⬜ |

## Desempenho e memória

As medições estão em [PERFORMANCE.md](PERFORMANCE.md).

| Item | Situação |
|---|---|
| zram zstd com tamanho igual à RAM em placas de 1 GB | ✅ QEMU `raspi3b`/`raspi4b` (kernel do Pi): `zram: 917 MiB swap (zstd)`; QEMU `virt` |
| MGLRU com proteção contra *thrashing* (`min_ttl_ms=1000`) | ✅ QEMU |
| Desktop protegido do OOM killer (`oom_score_adj` −800), páginas web +500 | ✅ QEMU (labwc e pionix-shell −800, também depois de a barra reiniciar) |
| Navegador: VP9 não oferecido, H.264 sim, até 480p numa placa de 1 GB | ✅ QEMU (`MediaSource.isTypeSupported`) |
| Memória antes e depois, 1 GB e 4 GB (ocioso, página, YouTube, depois de fechar) | ✅ QEMU: ocioso 184 / 226 MiB; página simples 493 → 348 MiB (1 GB) e 724 → 409 MiB (4 GB); ver [PERFORMANCE.md](PERFORMANCE.md) |
| Página do YouTube com 1 GB não é encerrada por falta de memória | ✅ QEMU (na 0.0.3 era encerrada) |
| Vídeo do YouTube tocando no emulador | ❌ não começou nem na 0.0.3 nem na 0.0.4 nas medições finais (a 0.0.3 tocava horas antes); causa externa ao Pionix, ver [PERFORMANCE.md](PERFORMANCE.md) |
| Decodificação H.264 por hardware (`bcm2835-codec`, `v4l2h264dec`) | ⬜ plugin na imagem (conferido); o QEMU não emula o decodificador |
| Memória, fluidez e vídeo 360p/480p (Pi 3 B+) e 720p/1080p (Pi 4) no hardware | ⬜ |

## Gerenciador de tarefas e de dispositivos

| Item | Situação |
|---|---|
| Relatório em texto (`--list`): memória, CPU, processos, labwc protegido | ✅ QEMU |
| Finalizar tarefa pela interface (pesquisa + Delete) | ✅ QEMU |
| Categorias do Gerenciador de dispositivos | ✅ QEMU |
| Atualização ao conectar um mouse USB com o sistema ligado | ✅ QEMU (eventos udev) |
| Temperatura, subtensão, GPU v3d (`gpu_stats`), Wi-Fi/Bluetooth/HDMI do Pi | ⬜ o QEMU não tem esses dispositivos; no emulador eles aparecem como "não encontrado"/"não mensurável" |

## Problemas conhecidos

- A reprodução automática com som é bloqueada sem um clique (política padrão
  do WebKit). Em sites como o YouTube é preciso clicar em reproduzir.
- O WebKit pede mídia em trechos (`Range`); um servidor HTTP que não aceita
  `Range` (como o servidor de teste do Python) faz o `<audio>` falhar com
  "formato não suportado". Servidores reais aceitam `Range`; o servidor do
  teste passou a aceitar também.
- Todos os números de desempenho vêm do emulador (CPU emulada, sem GPU, sem
  decodificador de vídeo): servem para comparar versões, não para prever o Pi.
- Fontes CJK e emoji continuam ausentes.

## Evidências

Em [tests/results/v0.0.4-alpha/](../tests/results/v0.0.4-alpha/):
`verify-image.log`, resultados e registros dos testes `raspi3b`/`raspi4b`,
resultados, transcrição, capturas e o WAV do teste da interface, e as
medições de memória (0.0.3 e 0.0.4, 1 GB e 4 GB, em `memory/`) e registros da
investigação da memória do navegador e do YouTube (em `probes/`).
