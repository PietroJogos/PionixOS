# Pionix Desktop — estudo de referências e identidade visual (0.0.2 Alpha)

Este documento registra **o que foi estudado** em outros ambientes de trabalho,
**que princípios de usabilidade** foram adotados e **como a identidade visual
original** do Pionix foi construída. Nenhum código, ícone, imagem, fonte, som ou
outro recurso gráfico desses sistemas foi copiado ou incluído no Pionix OS.

## 1. Restrições do hardware

Raspberry Pi 3 Model B+: 4× Cortex-A53 a 1,4 GHz, **1 GB de RAM** (dividida com a
GPU), VideoCore IV (OpenGL ES 2.0), cartão microSD (E/S lenta), saída HDMI.

Consequências de projeto:

- **Sem efeitos caros**: nada de desfoque de fundo, transparência composta em
  tempo real, animações contínuas ou sombras grandes. Bordas arredondadas e cores
  sólidas dão acabamento moderno sem custo.
- **Poucos processos**: o shell inteiro (área de trabalho, barra, menu, calendário,
  notificações, painéis rápidos) é **um único processo** Python/GTK 3; o compositor
  é o labwc (C, wlroots). Não há daemon de configuração, indexador de arquivos nem
  serviço de busca residente.
- **Imagens prontas no cache**: o papel de parede é SVG (alguns KB no cartão),
  renderizado uma vez no tamanho exato da tela, em uma thread, e guardado como PNG
  em `~/.cache/pionix`.
- **Software como reserva**: se a GPU falhar, a sessão reinicia com renderização
  por software (pixman); se ainda falhar, o usuário volta ao console de texto.

## 2. Referências estudadas (somente como estudo de usabilidade)

| Referência | O que funciona bem | O que evitamos no Pi 3 B+ | Decisão no Pionix |
|---|---|---|---|
| **Ubuntu GNOME** | Busca como ponto central; poucas opções por tela; configurações agrupadas por categoria com barra lateral | Visão de atividades animada; GNOME Shell + Mutter exigem mais RAM e GPU do que o Pi 3 tem | Pesquisa no menu e na barra encontra **apps e páginas de configuração**; Configurações com barra lateral e busca |
| **Xfce** | Leveza; painel configurável; menus de contexto previsíveis | Aparência datada por padrão; muitas opções expostas | Barra com posição/tamanho/títulos configuráveis, mas só três opções visíveis |
| **LXQt** | Modularidade (cada peça é um programa); baixo uso de memória | Integração visual irregular entre módulos | Componentes separados por função (compositor, shell, Configurações, apps), com **um único tema** gerado para todos |
| **Raspberry Pi OS (Wayland)** | Prova que labwc + wlroots funcionam bem no Pi; barra simples | — | Mesma família técnica (labwc/wlroots, Wayland), com interface e arte próprias |
| **Windows** | Familiaridade: botão iniciar no canto, barra de tarefas com janelas abertas, relógio e bandeja à direita, menu de contexto na área de trabalho, Alt+F4, Ctrl+Alt+Del, tecla Super abre o menu | — | Esses **padrões de interação** foram adotados; nenhum ícone, logotipo, som, fonte ou arquivo do Windows foi usado |

Padrões de usabilidade adotados (genéricos, comuns a vários sistemas):

1. **Tudo a um clique do canto**: logotipo à esquerda abre o menu; relógio à direita
   abre o calendário; ícones de rede/volume/notificações abrem painéis rápidos.
2. **Pesquisa em qualquer lugar**: digitar com o menu aberto já filtra; Super+S.
3. **Fechar sem esforço**: todo painel fecha com Esc ou clique fora.
4. **Confirmação só para ações destrutivas** (desligar, reiniciar, excluir, esquecer
   rede); mudanças de aparência aplicam na hora.
5. **Reversão automática** de resolução de tela (15 s) para nunca deixar o usuário
   sem imagem.
6. **Mensagens em português claro**, com o motivo e o próximo passo
   ("Verifique se dtparam=audio=on está em /boot/config.txt…").

## 3. Identidade visual original

### Nome e conceito

"Pionix" vem de **píon** (partícula subatômica). A arte usa a ideia de **núcleo e
órbita**: um ponto central (o sistema) e um elétron em órbita (o usuário em
movimento). Os nomes das cores seguem o tema.

### Paleta

| Nome | Hex | Uso |
|---|---|---|
| Píon | `#14B8A6` | cor de destaque padrão, logotipo, seleção |
| Quark | `#7C5CFF` | destaque alternativo, gradientes |
| Elétron | `#FFC145` | ponto de atenção, avisos, elétron do logotipo |
| Espaço | `#0B1220` | fundo escuro (tema escuro, barra) |
| Névoa | `#F5F7FB` | fundo claro (tema claro) |

Outras cores de destaque escolhíveis: azul, verde, âmbar, coral, rosa.

### Elementos desenhados para o Pionix (todos SVG, licença MIT)

- **Logotipo**: quadrado arredondado com gradiente verde-água → índigo, haste
  branca (o "i"), anel orbital e elétron âmbar. `usr/share/pionix/logo/`.
- **Papéis de parede** (1920×1080, escaláveis): *Órbita* (padrão, escuro),
  *Aurora* (claro), *Horizonte* (entardecer), *Grafite* (minimalista).
- **Ícones de aplicativos** (10): "squircle" com gradiente e um glifo branco de
  traço — Terminal, Configurações, Arquivos, Editor, Monitor, Registros,
  Diagnóstico, Ajuda, Energia, Sobre.
- **Ícones de interface** (45): traço único de 1,75 px em grade de 24 px, cor
  herdada do tema (`currentColor`), para claro e escuro.
- **Cursores do mouse** (14 formas + nomes alternativos, 24/32/48 px): gerados no build por
  `external/board/common/art/make-cursors.py` a partir de formas vetoriais
  próprias (seta, mão, texto, redimensionar, mover, espera animada, etc.).
- **Decoração de janelas**: tema labwc gerado (`openbox-3/themerc` + botões SVG),
  barra de título com cantos de 10 px, botões minimizar/maximizar/fechar próprios,
  fechar em vermelho ao passar o mouse.

Visualização de toda a arte: `scripts/make-identity-preview.sh` gera
`docs/design/identity.html`.

### Tipografia

DejaVu Sans (licença livre, já usada pelo Buildroot) — boa cobertura de acentos
do português e legível em telas de baixa densidade.

## 4. Arquitetura gráfica (resumo)

```
 tty1 → login automático (usuário pionix) → /etc/profile.d/pionix-desktop.sh
      → pionix-session → dbus-run-session → labwc (Wayland, wlroots 0.19)
          ├─ pionix-shell    área de trabalho, barra, menu, calendário, rede,
          │                  volume, notificações (servidor org.freedesktop.Notifications)
          │   └─ pionix-toplevel  (C) lista/ativa/minimiza janelas via wlr-foreign-toplevel
          ├─ pionix-idle     desliga a tela por inatividade (swayidle + wlr-randr)
          └─ apps: Configurações, Arquivos, Editor de texto, Terminal (foot)
 Ações de root (desligar, fuso horário, HDMI…) → sudo -n pionix-admin (lista fechada)
```

Detalhes: [ARCHITECTURE.md](ARCHITECTURE.md).
