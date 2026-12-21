# Instalação do Pionix OS 0.0.4 Alpha

> ⚠️ **Versão Alpha experimental.** Não use para dados importantes. A compatibilidade
> com o Raspberry Pi 4 foi corrigida a partir do diagnóstico dos arquivos de boot e
> testada em emulador (QEMU); **ainda não foi confirmada em um Raspberry Pi 4 físico**.
> Veja [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

## 1. Material

| | Raspberry Pi 3 Model B+ | Raspberry Pi 4 Model B (1, 2, 4 ou 8 GB) |
|---|---|---|
| Fonte | **5,1 V / 2,5 A**, micro-USB | **5,1 V / 3 A**, USB-C (fonte oficial recomendada) |
| Vídeo | HDMI (conector grande) | **micro-HDMI**: use a porta **HDMI0**, a mais próxima da entrada USB-C |
| Cartão | microSD de 8 GB ou mais (testado em emulação com 2 GB e 64 GB) | idem |
| Entrada | teclado e mouse USB | teclado e mouse USB (portas pretas USB 2.0 ou azuis USB 3.0) |
| Rede (opcional) | Ethernet ou Wi-Fi 2,4/5 GHz | Ethernet Gigabit ou Wi-Fi 2,4/5 GHz |

Fontes fracas causam travamentos, um raio na tela e o aviso "Alimentação
insuficiente". O Pionix mostra a fonte recomendada para a placa detectada.

## 2. Baixar e conferir

Baixe da página de versões do GitHub:

- `PionixOS-0.0.4-Alpha-ARM64.img.xz` (imagem do cartão, a mesma para Pi 3 B+ e Pi 4)
- `SHA256SUMS.txt`

Confira a integridade antes de gravar.

Windows (PowerShell):

```powershell
Get-FileHash .\PionixOS-0.0.4-Alpha-ARM64.img.xz -Algorithm SHA256
```

Linux ou macOS:

```sh
sha256sum -c SHA256SUMS.txt --ignore-missing
```

O valor precisa ser idêntico ao da linha correspondente em `SHA256SUMS.txt`.

## 3. Gravar o cartão

Use o **Raspberry Pi Imager** (*Escolher SO → Usar personalizado*, e recuse a
"personalização do SO") ou o **balenaEtcher**. Os dois aceitam o `.img.xz` sem
descompactar.

- O projeto **nunca grava discos automaticamente**: confira duas vezes qual é o
  cartão, porque todo o conteúdo dele será apagado.
- Depois de gravar, o Windows mostra só a unidade `PIONIXBOOT`. **Não aceite
  formatar** a outra partição: ela é o sistema (EXT4).

## 4. Primeiro boot

1. Conecte monitor, teclado e mouse **antes** de ligar a fonte (no Pi 4, use a
   porta micro-HDMI **HDMI0**).
2. Ligue. No primeiro boot o sistema expande a partição para ocupar o cartão todo,
   o que leva alguns segundos a mais.
3. Aparece a tela `PIONIX OS / Version 0.0.4 Alpha / Hardware: Raspberry Pi ...`
   e, em seguida, a área de trabalho abre sozinha.

Para ficar no modo texto: Ctrl+C durante "iniciando a área de trabalho", ou crie
um arquivo vazio `pionix-nogui` na unidade `PIONIXBOOT`.

### Raspberry Pi 4: se não aparecer imagem

A versão 0.0.2 não iniciava no Pi 4: o LED verde piscava e a TV perdia o sinal
depois de alguns segundos. A causa era o `config.txt`, que forçava o firmware do
Pi 3 (`start.elf`); além disso, a imagem não trazia o firmware `start4.elf` nem a
árvore de dispositivos BCM2711. A 0.0.3 corrige isso. Se ainda não houver imagem:

1. Use a porta **HDMI0** e um cabo micro-HDMI que funcione com outro sistema.
2. Atualize o bootloader (EEPROM) do Pi 4: no Raspberry Pi Imager escolha
   *Misc utility images → Bootloader → SD Card Boot*, grave em **outro** cartão,
   ligue o Pi 4 com ele até o LED verde piscar continuamente e regrave o Pionix.
3. Se a TV não detectar a resolução, acrescente ao fim da linha única de
   `PIONIXBOOT/cmdline.txt` (sem quebrar a linha):
   `video=HDMI-A-1:1280x720@60 video=HDMI-A-2:1280x720@60`
4. Conte as piscadas do LED verde (código de erro do bootloader) e informe no
   relato do teste ([docs/HARDWARE_TEST.md](docs/HARDWARE_TEST.md)).

## 5. Pionix Browser

Abra pelo menu (*Pionix Browser*) ou pelo ícone da área de trabalho. Precisa de
internet (cabo de rede ou Wi-Fi em Configurações > Rede).

- Barra de endereço: digite um endereço (`wikipedia.org`) ou um termo de pesquisa.
  O mecanismo padrão é o DuckDuckGo; troque em Menu → Configurações e privacidade.
- Atalhos: Ctrl+T nova aba, Ctrl+W fechar aba, Ctrl+L barra de endereço,
  Ctrl+D favoritar, Ctrl+H histórico, Ctrl+J downloads, Ctrl+F localizar,
  Ctrl+Shift+N janela privada, F11 tela cheia, Ctrl + / Ctrl − zoom.
- Downloads vão para a pasta `Downloads` da pasta pessoal (configurável).
- No Pi 3 B+ (1 GB de RAM) as abas compartilham um único processo e as abas
  paradas há mais tempo são suspensas quando a memória acaba. Prefira poucas abas
  abertas; sites pesados (vídeo em alta resolução, aplicativos web grandes) podem
  ficar lentos.

## 6. Acesso remoto: SSH e SFTP

O servidor SSH vem **desligado**. Para ligar pela interface:

1. Configurações > Rede > **Acesso remoto (SSH e SFTP)**.
2. Defina a senha do usuário `pionix` (mínimo de 8 caracteres). O login
   automático na tela continua sem senha.
3. Ligue o **Servidor SSH**. A página mostra o endereço IP e a impressão digital
   da chave do aparelho; confira-a na primeira conexão.

De outro computador da mesma rede:

```sh
ssh pionix@<endereço IP>
sftp pionix@<endereço IP>
```

No Windows, o PowerShell já tem `ssh` e `sftp`; o WinSCP e o FileZilla também
funcionam com SFTP (porta 22).

Sem monitor (headless), antes do primeiro boot, na unidade `PIONIXBOOT`:

- crie um arquivo vazio chamado `ssh` (liga o servidor);
- crie `userconf.txt` com uma linha `pionix:<senha criptografada>`. Gere a senha
  criptografada num Linux ou macOS com `openssl passwd -6`.

Os dois arquivos são apagados depois de usados. Por segurança, o usuário `root`
não entra por SSH e senhas vazias são recusadas. Use o SSH apenas em redes de
confiança.

## 7. Pen drives e HDs USB

Ao conectar, a unidade é montada em `/media/<nome>` e aparece no Arquivos.
Formatos: FAT32, exFAT, NTFS e EXT4. Antes de
retirar, clique em **Ejetar** no Arquivos.

## 8. Coletar registros em caso de problema

Configurações > Sistema > **Exportar logs para o cartão**: a pasta `pionix-logs`
aparece na unidade `PIONIXBOOT`. Sem interface, use `pionix-diag --export` no
terminal como root. Anexe os registros ao relato no GitHub.
