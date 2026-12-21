# Relatório de build e testes — Pionix OS 0.0.4 Alpha

- **Data:** 2026-12-21
- **Alvo:** `rpi_arm64`: Raspberry Pi 3 Model B+ (BCM2837B0) e Raspberry Pi 4
  Model B (BCM2711), ARM64, uma única imagem para as duas placas
- **Situação:** compilado e testado em emulador. **Nenhuma mudança desta versão
  foi testada em um Raspberry Pi físico.** A 0.0.3 foi usada pelo mantenedor
  num Pi 4 (relato, sem registros anexados).

As evidências estão em [tests/results/v0.0.4-alpha/](tests/results/v0.0.4-alpha/).
Nenhum resultado foi simulado: os números abaixo foram copiados dos registros
dessa pasta. O relatório da 0.0.3 foi preservado em
[tests/results/v0.0.3-alpha/BUILD_REPORT-0.0.3.md](tests/results/v0.0.3-alpha/BUILD_REPORT-0.0.3.md).

## 1. Ambiente de build

| Item | Valor |
|---|---|
| Host | Windows 11 + WSL2, Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2 x86_64 |
| CPU / RAM do WSL | 12 threads / 15 GiB |
| GCC do host | 15.2.0 (Ubuntu 15.2.0-16ubuntu1) |
| Buildroot | 2026.02.3 LTS, commit `679b9ead7620bbf193620d1ebf56f53c1764d37a` |
| Toolchain | Bootlin aarch64 glibc stable 2025.08-1 (GCC 14.3.0) |
| Kernel | Linux 6.12.61 (fork raspberrypi/linux) + `linux-pionix.fragment` → `6.12.61-pionix` |
| Kernel de teste (só QEMU, fora da imagem) | mesmo código-fonte, `virt` + virtio + áudio USB → `6.12.61-pionix-qemu` |
| Emulador | QEMU 10.2.1 |

Componentes novos: PulseAudio 17.0, alsa-plugins 1.2.12, SpeexDSP 1.2.1,
libsndfile 1.2.2, libltdl (libtool 2.4.6), libgudev 238; plugins GStreamer
`pulseaudio`, `video4linux2` e `videoparsersbad`; labwc com o módulo próprio
`pionix-anim`. Lista completa: [legal/manifest.csv](legal/manifest.csv)
(123 pacotes; 0.0.3: 117).

## 2. Compilação

| Etapa | Resultado |
|---|---|
| Build completo e recompilações incrementais | **OK**, exit 0 |
| `./build.sh legal-info` | OK |

| Arquivo | Tamanho | SHA-256 |
|---|---|---|
| `PionixOS-0.0.4-Alpha-ARM64.img` | 1 614 807 040 B (1540 MiB) | `9bce6a23b5794e760c6aa91bf7538a41fb8ee5cc350a48f5e8e8c767a65c3b38` |
| `PionixOS-0.0.4-Alpha-ARM64.img.xz` | 148 036 468 B (141 MiB) | `5ed4124ce22813819f8372e3b4cb8bf35b4fa9bd37e7f172609673843afb3595` |
| `PionixOS-0.0.4-Alpha-all-sources.tar` | 760 207 360 B (725 MiB) | em `PionixOS-0.0.4-Alpha-all-sources.tar.sha256` |

## 3. Testes da imagem final

Todos com a imagem acima, pelo `scripts/dev-tests.sh` (no Windows,
`dev-tests.bat`).

| Teste | Resultado | Evidência |
|---|---|---|
| Verificação offline (`verify-image.sh`) | **264/264 PASS** | [verify-image.log](tests/results/v0.0.4-alpha/verify-image.log) |
| Boot QEMU `raspi3b` (kernel e DTB do Pi 3 B+, dois boots) | **28/28 PASS** | `raspi3b-*` em tests/results/v0.0.4-alpha |
| Boot QEMU `raspi4b` (kernel e DTB do Pi 4, dois boots) | **26/26 PASS** | `raspi4b-*` em tests/results/v0.0.4-alpha |
| Interface gráfica QEMU `virt` (`gui-test.py`) | **84/84 PASS** | [gui-results.txt](tests/results/v0.0.4-alpha/gui-results.txt), [gui-shots/](tests/results/v0.0.4-alpha/gui-shots/) |
| Memória 1 GB e 4 GB, 0.0.3 × 0.0.4 (`mem-test.py`) | ver abaixo | [memory/](tests/results/v0.0.4-alpha/memory/) |

Além do que a 0.0.3 testava (sessão, menu, Configurações, janelas, teclado
ABNT2, notificações, navegador com HTTPS e certificados inválidos recusados,
isolamento, download, USB, SSH/SFTP), o teste da interface cobre: PulseAudio
com uma placa de som USB emulada (saída gravada num WAV e conferida), volume e
mudo, `aplay` pelo servidor de som, `<audio>` numa página, registro das
animações do compositor, Gerenciador de tarefas (finalizar um processo pela
interface) e Gerenciador de dispositivos (mouse USB conectado com o sistema
ligado).

### Memória (emulador; detalhes em [docs/PERFORMANCE.md](docs/PERFORMANCE.md))

| Momento | 1 GB: 0.0.3 | 1 GB: 0.0.4 | 4 GB: 0.0.3 | 4 GB: 0.0.4 |
|---|---:|---:|---:|---:|
| ocioso | 169 | 184 | 223 | 226 |
| página (example.com) | 493 | 348 | 724 | 409 |
| YouTube | 510 (página encerrada) | 763 (página aberta) | 1313 | 1083 |
| depois de fechar | 170 | 187 | 259 | 273 |

MiB em uso (`MemTotal − MemAvailable`). Nas duas versões o vídeo do YouTube
ficou parado em 0:00 no emulador nessas medições; mais cedo, no mesmo dia, a
0.0.3 tocava ali. A causa é externa ao Pionix e está descrita em
PERFORMANCE.md.

## 4. Problemas encontrados pelos testes e corrigidos

| # | Problema (evidência) | Correção |
|---|---|---|
| 1 | Interface do navegador com 298 MiB de PSS sem GPU; uma janela WebKit mínima, sem código do Pionix, também ([probe](tests/results/v0.0.4-alpha/probes/browser-memory-dmabuf.txt)) | renderizador DMA-BUF do WebKit desligado quando não há composição pela GPU: 127 MiB |
| 2 | Página do YouTube encerrada pelo WebKit com 1 GB e ~400 MiB livres (limite de 35 %, 0.0.3) e, numa primeira versão da 0.0.4, com ~500 MiB livres (limite de 50 %): o WebKit soma à página o que está na zram ([v004-1G-limit50-summary.txt](tests/results/v0.0.4-alpha/memory/v004-1G-limit50-summary.txt)) | limite de 75 % no perfil econômico; se a memória do sistema acabar, o kernel encerra páginas antes do desktop |
| 3 | No emulador o YouTube escolheu áudio E-AC-3 5.1: os *sinks* do GStreamer o anunciam para *passthrough*, que o Pionix não configura | Dolby/DTS informados como não suportados (`isTypeSupported`, `canPlayType`, `mediaCapabilities`) |
| 4 | Placa de som USB listada duas vezes nas saídas | corrigido na lista de saídas |
| 5 | Teste da interface: depois de trocar idioma e tema, a barra (`pionix-shell`) não tinha mais `oom_score_adj` −800. Ela reiniciava como `python3 /usr/bin/pionix-shell`, e o `pionix-memguard` reconhece o processo pelo nome | a barra reinicia executando o próprio script, com o nome `pionix-shell` |
| 6 | Teste da interface: `<audio>` da página de teste com erro 4 (formato não suportado). O servidor HTTP de teste (Python) não aceitava pedidos `Range`, que o WebKit usa para mídia | o servidor de teste passou a responder `Range` (206/416), como servidores reais; problema do teste, não do Pionix |

## 5. O que NÃO foi testado

- **Hardware físico:** nada da 0.0.4. Roteiro em
  [docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
- **Áudio do Raspberry Pi** (P2 `bcm2835`, HDMI `vc4-hdmi`): o QEMU não emula;
  foi testada uma placa de som USB emulada.
- **Vídeo do YouTube tocando** nas medições finais (parado em 0:00 nas duas
  versões no emulador), decodificação H.264 pela VideoCore, resoluções e
  quadros por segundo reais.
- **Animações no hardware**, GPU v3d/vc4, temperatura e subtensão.
- **Wi-Fi e Bluetooth:** não modificados nesta versão e não testados no
  emulador.

## 6. Como reproduzir

```bash
./build.sh                                          # check, fetch, configure, build, package, verify
scripts/dev-tests.sh quick                          # verify + boot raspi3b/raspi4b
scripts/dev-tests.sh gui                            # interface, navegador, som, SSH, USB, gerenciadores
PIONIX_MEM_SIZES="1G 4G" scripts/dev-tests.sh mem   # memória
python3 scripts/qemu/mem-compare.py <antes> <depois> 0.0.3 0.0.4
./build.sh legal-info                               # licenças + arquivo de fontes
```

No Windows: `dev-tests.bat` (usa o WSL). Teste no hardware real:
[docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md).
