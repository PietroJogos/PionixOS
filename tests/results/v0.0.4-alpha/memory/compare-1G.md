| Situação | 0.0.3: em uso (MiB) | 0.0.4: em uso (MiB) | diferença | 0.0.3: zram | 0.0.4: zram |
|---|---:|---:|---:|---:|---:|
| idle | 169 | 184 | +15 | 0 | 0 |
| browser-page | 493 | 348 | -146 | 0 | 0 |
| browser-youtube | 510 | 763 | +253 | 2 | 2 |
| after-close | 170 | 187 | +17 | 1 | 2 |

**idle**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 19 | 19 |
| pionix-shell | 55 | 55 |
| pulseaudio | — | 6 |
| **total (todos os processos)** | 87 | 95 |

**browser-page**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 17 | 16 |
| pionix-shell | 43 | 44 |
| pulseaudio | — | 6 |
| pionix-browser (interface) | 280 | 123 |
| WebKitWebProcess (páginas) | 76 | 75 |
| WebKitNetworkProcess | 41 | 41 |
| **total (todos os processos)** | 472 | 323 |

**browser-youtube** (vídeo tocando nas verificações: 0.0.3 [False, False, False, False, False], 0.0.4 [False, False, False, False, False]): PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 16 | 11 (1) |
| pionix-shell | 43 | 36 (5) |
| pulseaudio | — | 4 |
| pionix-browser (interface) | 289 | 119 |
| WebKitWebProcess (páginas) | 66 | 372 |
| WebKitNetworkProcess | 46 | 42 |
| **total (todos os processos)** | 474 | 599 |

**after-close**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.3 | 0.0.4 |
|---|---:|---:|
| labwc | 18 | 13 |
| pionix-shell | 52 | 43 (5) |
| pulseaudio | — | 4 |
| **total (todos os processos)** | 86 | 77 |

