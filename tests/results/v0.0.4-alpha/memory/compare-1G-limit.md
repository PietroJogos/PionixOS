| Situação | 0.0.4 limite 50%: em uso (MiB) | 0.0.4 limite 75%: em uso (MiB) | diferença | 0.0.4 limite 50%: zram | 0.0.4 limite 75%: zram |
|---|---:|---:|---:|---:|---:|
| idle | 182 | 184 | +2 | 0 | 0 |
| browser-page | 344 | 348 | +4 | 0 | 0 |
| browser-youtube | 336 | 763 | +427 | 9 | 2 |
| after-close | 167 | 187 | +20 | 7 | 2 |

**idle**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.4 limite 50% | 0.0.4 limite 75% |
|---|---:|---:|
| labwc | 19 | 19 |
| pionix-shell | 55 | 55 |
| pulseaudio | 6 | 6 |
| **total (todos os processos)** | 94 | 95 |

**browser-page**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.4 limite 50% | 0.0.4 limite 75% |
|---|---:|---:|
| labwc | 16 | 16 |
| pionix-shell | 44 | 44 |
| pulseaudio | 6 | 6 |
| pionix-browser (interface) | 123 | 123 |
| WebKitWebProcess (páginas) | 75 | 75 |
| WebKitNetworkProcess | 41 | 41 |
| **total (todos os processos)** | 323 | 323 |

**browser-youtube** (vídeo tocando nas verificações: 0.0.4 limite 50% [False, False, False, False, False], 0.0.4 limite 75% [False, False, False, False, False]): PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.4 limite 50% | 0.0.4 limite 75% |
|---|---:|---:|
| labwc | 7 (9) | 11 (1) |
| pionix-shell | 24 (19) | 36 (5) |
| pulseaudio | 4 (2) | 4 |
| pionix-browser (interface) | 112 (94) | 119 |
| WebKitWebProcess (páginas) | 76 | 372 |
| WebKitNetworkProcess | 46 | 42 |
| **total (todos os processos)** | 284 | 599 |

**after-close**: PSS por processo (MiB; swap entre parênteses)

| Processo | 0.0.4 limite 50% | 0.0.4 limite 75% |
|---|---:|---:|
| labwc | 10 (5) | 13 |
| pionix-shell | 31 (16) | 43 (5) |
| pulseaudio | 5 (2) | 4 |
| **total (todos os processos)** | 61 | 77 |

