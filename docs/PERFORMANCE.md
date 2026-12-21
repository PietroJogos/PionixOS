# Desempenho e memória — Pionix OS 0.0.4 Alpha

Data das medições: 2026-12-21. **Todas as medições foram feitas em emulador
(QEMU 10.2, máquina `virt`)**, não em um Raspberry Pi: CPU Cortex-A53 emulada
(muito mais lenta que a real), sem GPU VideoCore (renderização por software),
sem decodificador de vídeo e com reservas de memória do kernel diferentes das
do Pi. Os números servem para **comparar a 0.0.3 com a 0.0.4 nas mesmas
condições**, não para prever o valor exato no hardware. Nenhum número foi
estimado ou ajustado: todos foram copiados dos registros em
[tests/results/v0.0.4-alpha/memory/](../tests/results/v0.0.4-alpha/memory/).

## Como foi medido

`scripts/qemu/mem-test.py` inicia uma cópia da imagem (sem alterações) e lê do
kernel do sistema convidado, em quatro momentos:

| Momento | O que está aberto |
|---|---|
| ocioso | área de trabalho pronta, nada aberto (90 s depois do shell) |
| página | Pionix Browser com `https://example.com` |
| YouTube | Pionix Browser com um vídeo do YouTube (site real), ~150 s |
| depois de fechar | 60 s depois de fechar o navegador |

"Em uso" = `MemTotal − MemAvailable` de `/proc/meminfo`. Por processo, o PSS
(`/proc/<pid>/smaps_rollup`), que divide as bibliotecas compartilhadas entre
os processos e por isso soma o total real. Comparações feitas com
`scripts/qemu/mem-compare.py`. As duas versões rodaram na mesma hora, com o
mesmo kernel de teste e o mesmo vídeo. A imagem 0.0.4 medida é a anterior à
última correção (nome do processo da barra ao reiniciar, ver CHANGELOG), que
não muda o uso de memória; nas medições de 4 GB ela ainda tinha o limite de
50 % por página, que só vale no perfil econômico (até 2 GB) e por isso não
afeta 4 GB.

## Memória em uso no sistema (MiB)

### 1 GB de RAM (como o Raspberry Pi 3 B+)

| Momento | 0.0.3 | 0.0.4 | Diferença |
|---|---:|---:|---:|
| ocioso | 169 | 184 | +15 |
| página (example.com) | 493 | 348 | **−146** |
| YouTube | 510 ¹ | 763 ² | — |
| depois de fechar | 170 | 187 | +17 |

1. Na 0.0.3 a página do YouTube foi **encerrada por falta de memória** ("A
   página parou de funcionar"): o número baixo é de uma página que já não
   existia.
2. Na 0.0.4 a página do YouTube **continuou aberta** (carregou o player; o
   processo da página usava 372 MiB de PSS). O kernel não precisou encerrar
   nenhum processo (nenhuma mensagem de OOM no console).

Processo da interface do navegador (`pionix-browser`, PSS): **280 → 123 MiB**
com example.com e **289 → 119 MiB** com o YouTube.

### 4 GB de RAM (como um Raspberry Pi 4 de 4 GB)

| Momento | 0.0.3 | 0.0.4 | Diferença |
|---|---:|---:|---:|
| ocioso | 223 | 226 | +3 |
| página (example.com) | 724 | 409 | **−315** |
| YouTube | 1313 | 1083 | **−229** |
| depois de fechar | 259 | 273 | +13 |

Com o YouTube, por processo (PSS): interface do navegador **328 → 156 MiB**,
processo da página 655 → 590 MiB. As tabelas completas por processo estão em
[compare-1G.md](../tests/results/v0.0.4-alpha/memory/compare-1G.md) e
[compare-4G.md](../tests/results/v0.0.4-alpha/memory/compare-4G.md).

### O que aumentou

- **Ocioso, +3 a +15 MiB:** o servidor de som PulseAudio (6 MiB de PSS) e o
  `pactl subscribe` que atualiza o ícone de volume (1 MiB). É o custo da
  correção do áudio. A meta de **menos de 250 MB ocioso** foi atingida nas
  duas quantidades de RAM (184 e 226 MiB), no emulador.
- **YouTube com 1 GB:** a 0.0.4 usa mais porque a página não é mais encerrada.

## O que causou a redução

1. **Renderizador DMA-BUF do WebKit sem GPU.** Sem composição pela GPU (o
   caso do Pi 3 B+, de placas com até 2 GB e do emulador), o WebKitGTK 2.52
   ainda criava o renderizador DMA-BUF, que mantinha ~170 MB no processo da
   interface. Medido com 1 GB, interface do navegador (PSS):

   | Variante | PSS |
   |---|---:|
   | Pionix Browser, padrão (0.0.3) | 298 MiB |
   | `about:blank` | 292 MiB |
   | `WEBKIT_DISABLE_DMABUF_RENDERER=1` | **127 MiB** |
   | janela WebKit mínima, sem código do Pionix | 286 MiB |
   | janela mínima com `WEBKIT_DISABLE_DMABUF_RENDERER=1` | **119 MiB** |

   A janela mínima mostra que o custo vem do WebKit e não do código do
   Pionix. A 0.0.4 desliga esse renderizador quando não há composição pela
   GPU. Registro: [browser-memory-dmabuf.txt](../tests/results/v0.0.4-alpha/probes/browser-memory-dmabuf.txt).
2. **Limite de memória por página.** O WebKit encerra a página cujo uso
   (residente **mais** o que foi para a zram) passa do limite, mesmo com
   memória livre no sistema. Com 1 GB e o YouTube:

   | Limite (perfil econômico) | Resultado |
   |---|---|
   | 35 % da RAM (0.0.3) | página encerrada |
   | 50 % (primeira versão da 0.0.4) | página encerrada com ~500 MiB ainda disponíveis ([v004-1G-limit50-summary.txt](../tests/results/v0.0.4-alpha/memory/v004-1G-limit50-summary.txt)) |
   | **75 % (0.0.4 final)** | página aberta, 763 MiB em uso, sem OOM |

   Se o sistema todo ficar sem memória, o OOM killer do kernel encerra
   primeiro as páginas (`pionix-memguard`: páginas +500, desktop −800) e o
   MGLRU com `min_ttl_ms` faz isso acontecer em vez de travar a máquina
   trocando páginas com a zram.

## YouTube no emulador: o vídeo não começa (nas duas versões)

Nas medições de hoje o vídeo ficou parado em 0:00 no emulador **na 0.0.3 e na
0.0.4**, mesmo depois de dois cliques em reproduzir. Mais cedo no mesmo dia, a
0.0.3 tocava no emulador com 4 GB (placa de som emulada em uso em 3 de 4
verificações, [youtube-v003-1830.txt](../tests/results/v0.0.4-alpha/probes/youtube-v003-1830.txt));
três horas depois, a mesma imagem 0.0.3 não tocou mais
([youtube-v003-2125.txt](../tests/results/v0.0.4-alpha/probes/youtube-v003-2125.txt)).
Como nada mudou na 0.0.3, a causa está fora do Pionix (o que o YouTube envia
ou a temporização da CPU emulada), e **esse teste não serve hoje para
comparar as versões**. No Raspberry Pi 4 físico a 0.0.3 tocava o YouTube
(relato do mantenedor).

Uma observação durante a investigação: os *sinks* de áudio do GStreamer
anunciam AC-3/E-AC-3 (para *passthrough* HDMI) e o YouTube chegou a escolher
E-AC-3 5.1 no emulador. A 0.0.4 informa Dolby/DTS como não suportado aos
sites; isso não fez o vídeo começar no emulador.

Também foram testadas, sem que o vídeo começasse: VP9 permitido, sem limites
de memória, DMA-BUF ligado, buffers grandes, sem o script de mídia, sem o
PulseAudio, com o conjunto de plugins GStreamer da 0.0.3, com o código do
navegador da 0.0.3 e com as animações desligadas.

## CPU ociosa (emulador, 4 GB)

Tempo de CPU em 60 s com a área de trabalho parada, medido em
`/proc/<pid>/stat` (CPU emulada, mais lenta que a real; medição feita durante
a investigação, sem registro guardado em `tests/results`):

| Processo | CPU em 60 s |
|---|---:|
| pionix-shell (barra, relógio, ícones) | ~2,3–2,6 s |
| pionix-memguard (a cada 10 s) | ~1,4–1,6 s |
| labwc | ~0,4 s |

## O que falta medir no hardware

- Memória ociosa e com o YouTube no Pi 3 B+ (1 GB) e no Pi 4.
- Vídeo: 360p/480p no Pi 3 B+ e 720p/1080p no Pi 4, quadros perdidos e uso
  de CPU, com e sem o decodificador H.264 da VideoCore (`/dev/video10`).
- Fluidez das animações (modo leve no Pi 3 B+, completo no Pi 4 com v3d).
- Comportamento com muitas abas até faltar memória: a página deve ser
  encerrada sem travar o desktop.

O roteiro está em [HARDWARE_TEST.md](HARDWARE_TEST.md).
