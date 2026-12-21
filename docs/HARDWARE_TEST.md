# Teste do Pionix OS 0.0.4 Alpha em hardware físico (Raspberry Pi 3 B+ e Raspberry Pi 4)

> O mantenedor testou a **0.0.3** num **Raspberry Pi 4 físico**: boot, desktop,
> navegador, YouTube e Wi-Fi funcionaram; o áudio teve problemas e a RAM chegou
> a cerca de 1 GB com o navegador no YouTube. A **0.0.4** corrige o áudio, reduz
> o uso de memória do navegador e acrescenta animações, Gerenciador de tarefas e
> Gerenciador de dispositivos. **Tudo nesta versão foi testado apenas em emulador
> (QEMU)**; este roteiro é o que falta: o teste em hardware real. Os passos de
> gravação estão em [INSTALL.md](../INSTALL.md).

## Material

- Raspberry Pi 3 Model B+ com fonte **5,1 V / 2,5 A**, ou Raspberry Pi 4 com fonte
  **5,1 V / 3 A USB-C**.
- Cartão microSD (todo o conteúdo será apagado).
- Monitor/TV HDMI (de preferência com alto-falantes, para o áudio HDMI). No Pi 4,
  cabo **micro-HDMI na porta HDMI0** (ao lado do USB-C).
- Teclado e mouse USB. Para o áudio: **fone de ouvido ou caixa de som com plugue
  P2 (3,5 mm)** e, se tiver, um **fone/placa de som USB**.
- Opcional: cabo de rede, pen drive, outro computador para SSH.

## 1. O que deve acontecer

| Etapa | Esperado | Tempo aprox. |
|---|---|---|
| Ligar | LED vermelho aceso; LED verde piscando irregularmente (leitura do cartão) | 0-3 s |
| Kernel | Texto do kernel na HDMI (a tela pode piscar quando o driver vc4 assume) | 5-15 s |
| 1º boot | `Pionix: first boot - expanding root filesystem...` | +5-30 s |
| Tela inicial | `PIONIX OS / Version 0.0.4 Alpha / ... / System initialized.` | 15-45 s |
| Desktop | papel de parede *Órbita*, barra embaixo e notificação de boas-vindas | +10-40 s |

## 2. Lista de verificação (anote ✔ / ✘ e observações; diga se é Pi 3 B+ ou Pi 4 e quanta RAM)

**Regressões (o que já funcionava na 0.0.3 deve continuar funcionando)**
1. Boot, imagem HDMI sem perder o sinal, tela inicial com o modelo correto.
2. Teclado e mouse em todas as portas USB; pen drive aparece no Arquivos e ejeta.
3. **Wi-Fi**: conecte à sua rede (o Wi-Fi não foi alterado nesta versão).
   Ethernet, se tiver: Configurações > Rede mostra o IP.
4. Pionix Browser: `example.com`, `wikipedia.org`, um site de notícias (com cadeado).

**Áudio (principal correção da 0.0.4)**
5. Conecte o fone/caixa na saída **P2**. Abra Configurações > Dispositivos > **Som**:
   aparecem "Fone de ouvido (P2, 3,5 mm)" e "HDMI 1" (e "HDMI 2" no Pi 4)?
   Saídas sem nada conectado aparecem como "Nada conectado"?
6. Escolha o fone e clique **Testar som**: ouve o toque no fone? Escolha **HDMI 1** e
   teste de novo: o som sai pelo monitor/TV?
7. Volume e mudo: mova o controle e use o ícone de volume na barra (clique abre o
   painel; a lista de saídas também aparece ali). As teclas de volume do teclado
   funcionam? O mudo silencia e o ícone muda?
8. Conecte um **fone/placa de som USB**: aparece a notificação "Dispositivo de áudio
   conectado" e ele vira a saída atual? O teste toca nele? Desconecte: o som volta
   para a saída anterior?
9. Toque um vídeo no navegador (YouTube): o som sai na saída escolhida? Troque a
   saída **durante** o vídeo: o som acompanha?
10. Dois sons ao mesmo tempo (vídeo no navegador + "Testar som"): os dois tocam?
11. Há chiado, estalos ou cortes? Anote em qual saída (P2, HDMI, USB).

**Navegador e memória (principal objetivo de desempenho)**
12. Abra o Gerenciador de tarefas (**Ctrl+Shift+Esc** ou menu > Gerenciador de
    tarefas) e anote, na aba **Desempenho**, a memória "Em uso" **com o desktop
    parado há 2 minutos** (meta: menos de 250 MB).
13. Abra um vídeo do YouTube e deixe tocar **5 minutos**. Anote:
    - a qualidade escolhida (engrenagem do player > Qualidade). Esperado: até
      **480p no Pi 3 B+** e até **1080p no Pi 4**;
    - se o vídeo fica fluido ou trava (quadros perdidos, áudio picotando);
    - a memória "Em uso" e "Memória comprimida (zram)" no Gerenciador de tarefas;
    - na aba Processos, a memória de "pionix-browser" e de "Página web".
14. Pi 4: em Menu do navegador > Sobre, anote a linha "Vídeo: ... decodificação por
    hardware: ativa/inativa".
15. Feche o navegador. Em 1 minuto a memória "Em uso" volta perto do valor do item 12?
16. Com 5 abas abertas por 10 minutos (uma delas com vídeo), o sistema continua
    respondendo? Se uma aba mostrar "A página parou de funcionar" por memória,
    anote o site. O desktop **não** deve travar.

**Animações e aparência**
17. Abra, feche, minimize (botão `_`) e maximize janelas: as animações aparecem e
    são fluidas? No Pi 3 B+ o modo automático é o **leve** (só esmaecer).
18. Configurações > Personalização > **Efeitos visuais**: troque Animações para
    "Completas", "Leves" e "Desligadas"; ligue Sombras e Transparência. A mudança
    vale na hora? Alguma janela ficou invisível, cortada ou com resto na tela?
19. Menus da barra (iniciar, volume, rede) abrem com uma transição curta?

**Gerenciador de tarefas e Gerenciador de dispositivos**
20. Gerenciador de tarefas > Desempenho: CPU, memória, zram, temperatura, disco e
    rede mudam com o uso? No Pi 4, "Placa gráfica (GPU)" mostra o uso 3D; no
    Pi 3 deve dizer "não mensurável neste modelo".
21. Abra o Editor de texto, selecione-o em Processos e clique **Finalizar tarefa**:
    ele fecha? Processos do sistema (labwc, pionix-shell) não podem ser finalizados.
22. Gerenciador de dispositivos (menu > Gerenciador de dispositivos): confira
    CPU, RAM (tipo LPDDR2/LPDDR4 e quantidade), GPU, Áudio (P2, HDMI), USB,
    Bluetooth, Wi-Fi (brcmfmac), Ethernet, Armazenamento (cartão microSD),
    Monitores (nome do monitor pelo EDID), Teclados e Mouses. Algum item com ⚠?
23. Com o Gerenciador de dispositivos aberto, conecte e remova um pen drive ou
    mouse USB: a lista se atualiza sozinha em 1-2 s?

**Estabilidade**
24. Depois de 30 minutos de uso (navegador + vídeo + arquivos), houve travamento?
    Anote a temperatura e se apareceu aviso de subtensão.
25. Desligar e Reiniciar pelo menu funcionam?

## 3. Coletar os registros

Configurações > Sistema > **Exportar logs para o cartão** (ou `pionix-diag
--export` como root no terminal). A pasta `pionix-logs` na unidade `PIONIXBOOT`
contém os registros do boot, do kernel, da sessão gráfica e do sistema. Para o
áudio e a memória, rode também num terminal (como usuário `pionix`) e anexe a saída:

```
pactl list sinks short; pactl info | grep Default
pionix-taskmgr --list
pionix-devmgr --list
cat /proc/asound/cards; free -m; cat /proc/swaps
```

## 4. Problemas comuns

| Sintoma | Causa provável / ação |
|---|---|
| Nada na tela, LED verde não pisca | Cartão mal gravado: regrave e confira o SHA-256 |
| Pi 4: tela de diagnóstico do bootloader, LED piscando em padrão | Atualize a EEPROM (ver INSTALL.md, seção 4) e anote o padrão do LED |
| Pi 4: imagem some depois de alguns segundos | Use a porta HDMI0; acrescente `video=HDMI-A-1:1280x720@60 video=HDMI-A-2:1280x720@60` ao fim de `cmdline.txt` |
| Sem som em nenhuma saída | Configurações > Som mostra "Servidor de som parado"? Reinicie a sessão (Sair). Anexe `pactl info` e `cat /proc/asound/cards` |
| Sem som pela HDMI | A TV/monitor precisa ter alto-falante e entrada de áudio HDMI; escolha "HDMI 1" (Pi 4: a porta do cabo) |
| Estalos no fone P2 | Anote; a saída P2 do Raspberry Pi é de baixa qualidade por natureza (PWM) |
| Animações lentas | Configurações > Personalização > Efeitos visuais > Animações: "Leves" ou "Desligadas" |
| Navegador lento ou aba "A página parou de funcionar" | Esperado com 1 GB de RAM em sites pesados: feche abas; anote o site |
| SSH recusa a conexão | O servidor vem desligado: ligue em Configurações > Rede e defina a senha |

## 5. Recuperação

- **Desktop não abre ou trava no início**: crie um arquivo vazio `pionix-nogui` na
  partição `PIONIXBOOT` (pelo computador) e ligue o Pi: ele para no modo texto.
  Apague o arquivo para voltar ao desktop.
- **Efeitos visuais causam problemas**: no modo texto (ou por SSH), como usuário
  `pionix`: `printf 'mode=off\n' > ~/.config/labwc/pionix-animations` e reinicie;
  ou apague `~/.config/pionix/settings.json` para voltar a todas as configurações
  padrão.
- **Som**: `pulseaudio -k` reinicia o servidor de som da sessão; para usar o ALSA
  diretamente (sem o servidor de som), remova `/etc/asound.conf` como root.
- **Memória comprimida (zram)**: para desativar, como root,
  `touch /etc/pionix/no-zram` e reinicie. Prioridades contra falta de memória:
  `touch /etc/pionix/no-memguard`.
- **Voltar à 0.0.3**: grave a imagem `PionixOS-0.0.3-Alpha-ARM64.img.xz` (página
  de versões do GitHub); a 0.0.4 não altera o firmware nem a EEPROM da placa.

### Modo texto e console serial

- Para desativar a área de trabalho: arquivo vazio `pionix-nogui` na partição
  `PIONIXBOOT`, ou `DESKTOP=no` em `/etc/pionix/desktop.conf`.
- Console serial (115200 8N1): GND→pino 6, RX do adaptador→GPIO14 (pino 8),
  TX do adaptador→GPIO15 (pino 10), **3,3 V apenas**. Login automático como root.
