| Situação | 0.0.3: em uso (MiB) | 0.0.4: em uso (MiB) | diferença | 0.0.3: zram | 0.0.4: zram |
|---|---:|---:|---:|---:|---:|
| idle | 223 | 226 | +3 | 0 | 0 |
| browser-page | 724 | 409 | -315 | 0 | 0 |
| browser-youtube | 1313 | 1083 | -229 | 0 | 0 |
| after-close | 259 | 273 | +13 | 0 | 0 |

**idle**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 19 | 19 |
| pionix-shell | 54 | 55 |
| pulseaudio | — | 6 |
| **total (todos os processos)** | 87 | 94 |

**browser-page**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 16 | 16 |
| pionix-shell | 43 | 44 |
| pulseaudio | — | 6 |
| pionix-browser (interface) | 315 | 123 |
| WebKitWebProcess (páginas) | 207 | 77 |
| WebKitNetworkProcess | 41 | 41 |
| **total (todos os processos)** | 638 | 324 |

**browser-youtube** (vídeo tocando nas verificações: 0.0.3 [False, False, False, False, False], 0.0.4 [False, False, False, False, False]): PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 17 | 16 |
| pionix-shell | 43 | 44 |
| pulseaudio | — | 6 |
| pionix-browser (interface) | 328 | 156 |
| WebKitWebProcess (páginas) | 655 | 590 |
| WebKitNetworkProcess | 56 | 55 |
| **total (todos os processos)** | 1115 | 885 |

**after-close**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 19 | 19 |
| pionix-shell | 53 | 54 |
| pulseaudio | — | 6 |
| **total (todos os processos)** | 89 | 97 |

