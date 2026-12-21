# Relatório de compatibilidade — Pionix OS 0.0.3 Alpha

Data: 2026-12-20. Imagem: `PionixOS-0.0.3-Alpha-ARM64.img.xz` (SHA-256 em
`SHA256SUMS.txt`).

> **Resumo honesto:** nenhum item desta versão foi testado em um Raspberry Pi
> físico. Tudo o que está marcado como "testado" foi verificado em **emulador
> (QEMU 10.2)**, na **imagem gerada** (inspeção offline) ou com o **WebKitGTK
> real em ambiente de desenvolvimento** (Linux x86-64). Itens que dependem do
> hardware estão na coluna "precisa de hardware" e no roteiro
> [HARDWARE_TEST.md](HARDWARE_TEST.md).

## Legenda

| Marca | Significado |
|---|---|
| ✅ testado | verificado automaticamente, com registro (ver "Evidências") |
| 🟡 parcial | parte verificada; o resto depende do hardware |
| ⬜ não testado | implementado, mas só pode ser verificado no Raspberry Pi |

## Placas

| Placa | Estado nesta versão |
|---|---|
| Raspberry Pi 3 Model B+ | suportada; 0.0.1 iniciou em hardware real (relato do mantenedor); 0.0.2 e 0.0.3 testadas só em emulador |
| Raspberry Pi 4 Model B (1–8 GB) | suportada a partir desta versão; **testada só em emulador** |
| Raspberry Pi 400, Compute Module 4 | DTB incluído; não testados de forma alguma |
| Pi 3 B, Pi 3 A+, Pi 5, Zero 2 W | fora do escopo desta versão |

## Raspberry Pi 4: causa da falha da 0.0.2 e correção

| Item | Situação |
|---|---|
| Causa encontrada | ✅ `config.txt` da 0.0.2 forçava `start_file=start.elf` / `fixup_file=fixup.dat`; a imagem não tinha `start4.elf`/`fixup4.dat` nem DTBs BCM2711. O Pi 4 carregava o firmware do Pi 3, perdia o HDMI após a tela do bootloader e o LED piscava (sintomas relatados) |
| Firmware do Pi 4 na imagem (`start4.elf`, `fixup4.dat`) | ✅ conferido na partição de boot (`verify-image.sh`) |
| DTBs `bcm2711-rpi-4-b`, `-400`, `-cm4`; overlays `vc4-kms-v3d-pi4`, `overlay_map.dtb` | ✅ conferidos |
| `config.txt` sem `start_file`/`fixup_file`, com seção `[pi4]` | ✅ conferido |
| Kernel com PCIe BCM2711, xHCI, GENET, emmc2 (SDHCI iProc), reset RPi, V3D | ✅ conferido no `.config` do kernel |
| Raiz por `PARTUUID=50494f4e-02` | ✅ boot em QEMU `raspi3b` e `raspi4b` |
| Boot do kernel com o DTB do Pi 4 até o terminal, reinício e desligamento | ✅ QEMU `raspi4b` (26/26 verificações em 4 de 4 execuções) |
| Bootloader EEPROM + `start4.elf` lendo o `config.txt` | ⬜ o QEMU carrega o kernel direto; o firmware não é executado |
| Saída de vídeo nas micro-HDMI, resolução por EDID | ⬜ o QEMU `raspi4b` não emula o HDMI/HVS |
| USB, Ethernet, Wi-Fi e Bluetooth do Pi 4 | ⬜ o QEMU `raspi4b` não emula PCIe/USB nem rede |
| Aceleração 3D (Mesa v3d) | 🟡 driver na imagem (conferido); funcionamento ⬜ |

## Raspberry Pi 3 Model B+

| Item | Situação |
|---|---|
| Boot até o terminal, teclado USB, framebuffer HDMI, expansão do cartão, reinício, desligamento | ✅ QEMU `raspi3b`: 28/28 verificações em 5 de 6 execuções. Em 1 execução (a primeira) o sistema não mostrou nada no console serial por 7 minutos; a causa não foi identificada (ver "Problemas conhecidos") |
| Área de trabalho com GPU VideoCore IV (vc4) | ⬜ o QEMU não emula a VideoCore; no emulador a sessão cai corretamente para o modo texto (✅) |
| Wi-Fi, Bluetooth, áudio | ⬜ |

## Pionix Desktop (QEMU `virt`, GPU virtual, renderização por software)

Resultados de `scripts/qemu/gui-test.py` na imagem final: **62 de 62 verificações aprovadas**.

| Item | Situação |
|---|---|
| Sessão gráfica automática, menu, pesquisa, Configurações (9 páginas), janelas, terminal, acentos ABNT2, notificações, tema/idioma | ✅ |
| Ethernet por DHCP | ✅ (rede virtual do QEMU) |
| Pendrive USB conectado com o sistema ligado: montado em `/media/PIONIXUSB` (`nosuid,nodev`, dono `pionix`), Ejetar | ✅ (pendrive FAT32 emulado no xHCI) |
| exFAT, NTFS, EXT4 em pendrives | 🟡 suporte no kernel e no script conferido; montagem real só testada com FAT32 |

## Pionix Browser

| Item | Situação |
|---|---|
| Abrir site real com HTTPS e certificado validado (`example.com` digitado → `https://`) | ✅ imagem em QEMU |
| Recusar certificado expirado, autoassinado e de outro host (badssl.com) | ✅ imagem em QEMU |
| HTML5/CSS/JavaScript: ES2022, CSS grid, canvas, localStorage, WebAssembly, fetch | ✅ imagem em QEMU |
| Formatos de mídia anunciados: MP4 (H.264) e WebM "probably" | ✅ imagem em QEMU (`canPlayType`); reprodução real de vídeo ⬜ |
| Download de 3 MiB com SHA-256 conferido | ✅ imagem em QEMU |
| Pesquisa pela barra de endereço (DuckDuckGo) | ✅ imagem em QEMU |
| Favorito com Ctrl+D, tela cheia com F11 | ✅ imagem em QEMU |
| Janela privada sem histórico | ✅ imagem em QEMU |
| Isolamento das páginas: processo web em namespaces próprios (bubblewrap) + seccomp | ✅ imagem em QEMU: namespaces user/pid/net/mnt separados do navegador, `Seccomp: 2` |
| Modo econômico: abas da janela num único processo web | ✅ imagem em QEMU |
| Abas, histórico, favoritos, zoom, localizar, sessão restaurada, preferências, página de certificado com "continuar" | ✅ WebKitGTK real em ambiente de desenvolvimento (0 exceções) |
| Desempenho com 1 GB (Pi 3 B+) e GPU real; sites pesados; vídeo | ⬜ |

## SSH e SFTP

| Item | Situação |
|---|---|
| Desligado por padrão, porta 22 fechada | ✅ imagem em QEMU |
| Definir senha (hash SHA-512, sem registrar a senha), ligar, chaves geradas no aparelho, impressão digital conferida | ✅ |
| Login por senha e por chave, senha errada e root recusados | ✅ (cliente OpenSSH do host) |
| SFTP: envio e recebimento, arquivo do usuário `pionix` | ✅ |
| Ativar sem monitor (`ssh` + `userconf.txt` na partição de boot) | ⬜ implementado, não testado |
| Senha de root bloqueada (sem `su` para root) | ✅ `verify-image.sh` |

## Memória e travamentos

| Item | Situação |
|---|---|
| zram (swap comprimida na RAM) ativo no boot | ✅ QEMU `raspi3b`, `raspi4b` e `virt` |
| Suspensão de abas com pouca memória | ✅ ambiente de desenvolvimento (forçado) |
| Travamentos relatados na 0.0.2 | 🟡 a causa não pôde ser reproduzida sem hardware; zram e os limites do navegador reduzem o risco de falta de memória. Confirmação ⬜ |

## Problemas conhecidos

- **QEMU `raspi3b`: 1 de 6 inicializações sem nenhuma saída** no console serial
  por 7 minutos (com `quiet`). As 5 seguintes, com a mesma imagem ou com as
  correções seguintes, passaram. A causa não
  foi encontrada; pode ser do emulador (o controlador SDIO do Wi-Fi emulado
  mostra timeouts) ou um travamento real no início do boot. Se acontecer no
  hardware, a ajuda está em [HARDWARE_TEST.md](HARDWARE_TEST.md).
- No emulador, a página de certificado inválido às vezes chegava como
  "Operation was cancelled" (libsoup/GnuTLS): 2 de 6 cargas num teste repetido.
  O navegador agora repete a carga uma vez nesse caso e mostra a página correta
  (6 de 6 no teste seguinte). No WebKitGTK nativo do ambiente de
  desenvolvimento, 9 de 9 cargas deram o erro de certificado direto.
- Erros de rede passageiros (por exemplo "Connection reset by peer" numa carga
  em 1 execução) mostram a página de erro do Pionix; recarregar resolve.
- Sem fontes CJK/emoji: na página de `example.com` a linha em chinês aparece
  como quadrados (captura `25-browser-example-com.png`). Limitação documentada,
  não corrigida nesta versão.
- A aparência das páginas e o desempenho do navegador no Pi 3 B+ (1 GB) não
  foram medidos.
- Pi 4: a escolha da resolução nas Configurações vale para as duas saídas HDMI
  ao mesmo tempo.

## Evidências

Em `tests/results/v0.0.3-alpha/`: `verify-image.log`, resultados e registros
seriais dos testes `raspi3b`/`raspi4b`, resultados, transcrição e capturas de
tela do teste da interface.
