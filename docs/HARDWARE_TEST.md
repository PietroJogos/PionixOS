# Teste do Pionix OS 0.0.3 Alpha em hardware físico (Raspberry Pi 3 B+ e Raspberry Pi 4)

> A versão 0.0.1 (modo texto) inicializou em um Pi 3 B+ físico. A 0.0.2 não
> iniciou num Pi 4 físico (relato do mantenedor: LED verde piscando, sinal HDMI
> perdido). Na **0.0.3** a causa foi corrigida e tudo foi testado **em emulador**
> (QEMU `raspi3b`, `raspi4b` e `virt`). Este roteiro serve para o primeiro teste
> em hardware real e para registrar o resultado. Os passos de gravação estão em
> [INSTALL.md](../INSTALL.md).

## Material

- Raspberry Pi 3 Model B+ com fonte **5,1 V / 2,5 A**, ou Raspberry Pi 4 com fonte
  **5,1 V / 3 A USB-C**.
- Cartão microSD (todo o conteúdo será apagado).
- Monitor/TV HDMI. No Pi 4, cabo **micro-HDMI na porta HDMI0** (ao lado do USB-C).
- Teclado e mouse USB. Opcional: cabo de rede, pen drive, outro computador para SSH.

## 1. O que deve acontecer

| Etapa | Esperado | Tempo aprox. |
|---|---|---|
| Ligar | LED vermelho aceso; LED verde piscando irregularmente (leitura do cartão) | 0-3 s |
| Pi 4 | Sem tela de diagnóstico do bootloader parada; o LED **não** fica piscando em padrão repetitivo | 0-5 s |
| Kernel | Texto do kernel na HDMI (a tela pode piscar quando o driver vc4 assume) | 5-15 s |
| 1º boot | `Pionix: first boot - expanding root filesystem...` | +5-30 s |
| Tela inicial | `PIONIX OS / Version 0.0.3 Alpha / ... / Hardware: Raspberry Pi ... / System initialized.` | 15-45 s |
| Desktop | papel de parede *Órbita*, barra embaixo e notificação de boas-vindas | +10-40 s |

Um LED verde piscando num padrão repetitivo (por exemplo 4 longas e 4 curtas) é
um código de erro do bootloader: anote o padrão.

## 2. Lista de verificação (anote ✔ / ✘ e observações; diga se é Pi 3 B+ ou Pi 4)

**Boot e vídeo**
1. Houve imagem desde o início, sem perder o sinal HDMI?
2. A tela inicial mostra o modelo correto (`Raspberry Pi 4 Model B Rev 1.x` ou
   `Raspberry Pi 3 Model B Plus Rev 1.3`)?
3. Pi 4: troque o cabo para a porta HDMI1 e reinicie: há imagem também?
4. Configurações > Tela: o monitor e as resoluções aparecem? A troca de resolução
   funciona e reverte sozinha em 15 s se você não confirmar?
5. A aceleração gráfica foi usada? Nos registros exportados
   (`pionix-logs/session-pionix/session.log`), a última linha `starting labwc`
   deve dizer `WLR_RENDERER=auto`, e não `pixman`. Anote se aparecer o aviso de
   renderização por software.

**Periféricos**
6. Teclado e mouse funcionam em todas as portas USB (no Pi 4, pretas e azuis)?
7. Conecte um pen drive: aparece notificação e o conteúdo no Arquivos? O botão
   **Ejetar** desmonta a unidade?
8. Ethernet: Configurações > Rede mostra o IP? (Pi 4: Gigabit)
9. Wi-Fi: procure redes e conecte. Bluetooth: ligue e procure dispositivos.
10. Áudio: HDMI e/ou fone de ouvido aparecem? "Testar som" toca um tom?

**Pionix Browser** (com internet)
11. Abra `wikipedia.org`, `example.com` e um site de notícias. As páginas carregam
    com o cadeado (HTTPS)? Anote o tempo aproximado de carregamento.
12. Pesquise um termo na barra de endereço; abra resultados em abas novas
    (botão do meio ou Ctrl+clique).
13. Favorite uma página (Ctrl+D); veja Histórico (Ctrl+H) e Favoritos.
14. Baixe um arquivo (por exemplo, um PDF): ele aparece em Downloads (Ctrl+J) e
    na pasta `Downloads`?
15. Tela cheia (F11) e um vídeo em tela cheia (YouTube ou outro): o vídeo toca?
    Anote fluidez e áudio.
16. Abra `https://expired.badssl.com/`: deve aparecer "Conexão não segura".
    Em Menu > Sobre o Pionix Browser, a linha "Isolamento das páginas (bubblewrap)" deve dizer
    "ativo".
17. Com 5 abas abertas por 10 minutos, o sistema continua respondendo? Anote a
    memória livre em Configurações > Sistema.

**SSH e SFTP** (de outro computador na mesma rede)
18. Configurações > Rede > Acesso remoto: defina a senha e ligue o servidor.
19. `ssh pionix@<IP>` entra? A impressão digital mostrada confere?
20. `sftp pionix@<IP>`: envie e baixe um arquivo (ou use WinSCP/FileZilla).
21. Desligue o servidor: a conexão passa a ser recusada?

**Estabilidade e energia**
22. Depois de 30 minutos de uso (navegador + arquivos), houve travamento? Anote a
    temperatura e se apareceu aviso de subtensão.
23. Desligar e Reiniciar pelo menu funcionam?

## 3. Coletar os registros

Configurações > Sistema > **Exportar logs para o cartão** (ou `pionix-diag
--export` como root no terminal). A pasta `pionix-logs` na unidade `PIONIXBOOT`
contém os registros do boot, do kernel, da sessão gráfica e do sistema. Anexe-os
ao relato do teste (issue no GitHub), com a lista acima preenchida.

## 4. Problemas comuns

| Sintoma | Causa provável / ação |
|---|---|
| Nada na tela, LED verde não pisca | Cartão mal gravado: regrave e confira o SHA-256 |
| Pi 4: tela de diagnóstico do bootloader, LED piscando em padrão | Atualize a EEPROM (ver INSTALL.md, seção 4) e anote o padrão do LED |
| Pi 4: imagem some depois de alguns segundos | Use a porta HDMI0; acrescente `video=HDMI-A-1:1280x720@60 video=HDMI-A-2:1280x720@60` ao fim de `cmdline.txt` |
| Texto aparece, mas a tela fica preta ao iniciar o desktop | Aguarde 30 s (reserva por software); senão crie `pionix-nogui` em `PIONIXBOOT` e envie os registros |
| Imagem cortada nas bordas (TV) | Configurações > Tela > "Compensar bordas cortadas" e reinicie |
| Raio na tela / "Alimentação insuficiente" | Fonte fraca: 5,1 V / 2,5 A (Pi 3 B+) ou 5,1 V / 3 A USB-C (Pi 4) |
| Navegador lento ou aba "suspensa para economizar memória" | Esperado com 1 GB de RAM: feche abas; anote o site |
| SSH recusa a conexão | O servidor vem desligado: ligue em Configurações > Rede e defina a senha |

### Modo texto e console serial

- Para desativar a área de trabalho: arquivo vazio `pionix-nogui` na partição
  `PIONIXBOOT`, ou `DESKTOP=no` em `/etc/pionix/desktop.conf`.
- Console serial (115200 8N1): GND→pino 6, RX do adaptador→GPIO14 (pino 8),
  TX do adaptador→GPIO15 (pino 10), **3,3 V apenas**. Login automático como root.
