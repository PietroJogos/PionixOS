# Teste do Pionix OS 0.0.2 Alpha no Raspberry Pi 3 Model B+ físico

> A versão 0.0.1 (modo texto) inicializou em um Pi 3 B+ físico. A **interface
> gráfica da 0.0.2 foi testada apenas em emulador** (QEMU `virt` com GPU virtual e
> renderização por software). Este roteiro serve para o primeiro teste em hardware
> real, com segurança, e para registrar o resultado.

## Material

- Raspberry Pi 3 Model B+ e fonte **5,1 V / 2,5 A** (fontes fracas causam
  travamentos e aviso de subtensão).
- Cartão microSD (64 GB testado no emulador; todo o conteúdo será apagado).
- Monitor/TV HDMI + cabo, **teclado e mouse USB**.
- Opcional: cabo de rede (Ethernet) e adaptador USB-serial 3,3 V.

## 1. Baixar, conferir e gravar

```powershell
Get-FileHash .\PionixOS-0.0.2-Alpha-ARM64.img.xz -Algorithm SHA256
```

Compare com `SHA256SUMS.txt`. Grave com o **Raspberry Pi Imager** (*Use custom*,
recuse as "customizações do SO") ou **balenaEtcher**. O projeto nunca grava discos
automaticamente: confira duas vezes qual é o cartão. Depois de gravar, o Windows
mostra só a unidade `PIONIXBOOT`; **não aceite formatar** a outra partição.

## 2. O que deve acontecer

| Etapa | Esperado | Tempo aprox. |
|---|---|---|
| Ligar | LED vermelho aceso; LED verde piscando | 0-3 s |
| Kernel | Texto do kernel na HDMI (a tela pode piscar quando o driver vc4 assume) | 5-15 s |
| 1º boot | `Pionix: first boot - expanding root filesystem...` | +5-30 s |
| Tela inicial | `PIONIX OS / Version 0.0.2 Alpha / ... / System initialized.` | 20-45 s |
| Desktop | `Pionix: iniciando a área de trabalho... (Ctrl+C para ficar no terminal)` e depois o papel de parede *Órbita*, a barra embaixo e a notificação de boas-vindas | +10-40 s |

Se aparecer `a aceleração gráfica falhou; tentando renderização por software`, a
GPU não pôde ser usada (anote isso!) e a área de trabalho abre mais lenta. Se
aparecer `não foi possível iniciar a área de trabalho gráfica`, o sistema volta ao
terminal; anote as últimas linhas mostradas.

## 3. Lista de verificação (anote ✔ / ✘ e observações)

**Área de trabalho**
1. Papel de parede, ícones (Terminal, Arquivos, Configurações) e barra aparecem?
2. O cursor do mouse (tema Pionix) aparece e se move com suavidade?
3. Clique no logotipo: o menu abre? Digite `term` e Enter: o Terminal abre?
4. Clique duplo num ícone da área de trabalho abre o app?
5. Botão direito na área de trabalho mostra o menu (papel de parede, terminal…)?
6. Arraste a janela pela barra de título; redimensione pela borda/canto;
   minimize, maximize e feche pelos botões. Clique na janela na barra de tarefas.
7. Clique no relógio: o calendário abre? A hora está certa (com internet)?
8. Clique no sino: a central de notificações abre?

**Configurações** (Super+I)
9. Sistema: mostra "Raspberry Pi 3 Model B Plus", Cortex-A53 4 núcleos, frequência
   variando, RAM ~900 MB, temperatura e "Alimentação: Normal"?
10. Tela: lista o monitor e as resoluções? Troque a resolução: a tela muda e a
    pergunta "Manter?" reverte sozinha em 15 s se você não responder?
11. Personalização: tema claro/escuro, cor de destaque e papel de parede mudam na hora?
12. Dispositivos: mouse e teclado aparecem? Troque o layout para ABNT2 e teste `ç`.
13. Áudio: aparecem "HDMI" e/ou "Fone de ouvido"? "Testar som" toca um tom?
14. Rede: com cabo, mostra IP? Wi-Fi: procure redes, conecte com senha.
    Bluetooth: ligue e procure dispositivos (anote se o adaptador não aparecer).
15. Idioma e região: troque para English e reabra as Configurações; volte ao português.
16. Energia: perfil da CPU; "Desligar a tela após inatividade".
17. Sobre: versão 0.0.2 Alpha e lista de limitações.

**Energia e desempenho**
18. Desligar pelo botão (logotipo → ⏻ → Desligar): a tela apaga; aguarde o LED
    verde parar e retire a fonte. Reiniciar também funciona?
19. Anote a sensação de desempenho (abrir menu, arrastar janelas) e a temperatura
    após 10 minutos (Configurações > Sistema).

## 4. Coletar os registros

Em Configurações > Sistema > **Exportar logs para o cartão** (ou, no terminal como
root pela serial, `pionix-diag --export`). Coloque o cartão no PC: a pasta
`pionix-logs` na unidade `PIONIXBOOT` contém os registros do boot, do kernel, da
sessão gráfica (`session-pionix/session.log`, `shell.log`) e do sistema. Anexe-os
ao relato do teste (issue no GitHub).

## 5. Problemas comuns

| Sintoma | Causa provável / ação |
|---|---|
| Nada na tela, LED verde não pisca | Cartão mal gravado: regrave e confira o SHA-256 |
| Texto aparece, mas a tela fica preta ao iniciar o desktop | Driver vc4/KMS: aguarde 30 s (reserva por software); senão crie `pionix-nogui` em `PIONIXBOOT` e envie os registros |
| Imagem cortada nas bordas (TV) | Configurações > Tela > "Compensar bordas cortadas" e reinicie |
| Resolução errada ou "sem sinal" | Em `PIONIXBOOT/cmdline.txt`, adicione `video=HDMI-A-1:1280x720@60` ao fim da linha |
| Raio na tela / "Subtensão detectada" | Fonte insuficiente: use 5,1 V / 2,5 A |
| Sem som | Configurações > Áudio: escolha a saída; monitores DVI não têm áudio |
| Wi-Fi não aparece | Envie os registros (`dmesg` mostra `brcmfmac`) |
| Mouse/teclado não respondem no desktop | Troque de porta USB; reinicie, use Ctrl+C na contagem para ficar no texto e envie os registros |

### Modo texto e console serial

- Para desativar a área de trabalho: arquivo vazio `pionix-nogui` na partição
  `PIONIXBOOT`, ou `DESKTOP=no` em `/etc/pionix/desktop.conf`.
- Console serial (115200 8N1): GND→pino 6, RX do adaptador→GPIO14 (pino 8),
  TX do adaptador→GPIO15 (pino 10), **3,3 V apenas**. Login automático como root.
