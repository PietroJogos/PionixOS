# Teste de inicialização no Raspberry Pi 3 Model B+ físico

> Esta versão **não foi testada em hardware real**. Os testes automatizados rodaram
> apenas em emulador (QEMU `raspi3b`), que não executa o firmware da GPU do Raspberry Pi.
> Este roteiro serve para fazer esse primeiro teste com segurança e registrar o resultado.

## Material

- Raspberry Pi 3 Model B+ e fonte **5 V / 2,5 A** (fontes fracas causam travamentos e
  alerta de subtensão).
- Cartão microSD de 64 GB (todo o conteúdo do cartão será apagado).
- Monitor/TV HDMI + cabo HDMI.
- Teclado USB (com fio, de preferência).
- Opcional: adaptador USB-serial 3,3 V (TX/RX/GND) para ver o console serial.

## 1. Baixar e conferir a imagem

Baixe `PionixOS-0.0.1-Alpha-ARM64.img.xz` e `SHA256SUMS.txt` da Pre-release e confira:

```powershell
Get-FileHash .\PionixOS-0.0.1-Alpha-ARM64.img.xz -Algorithm SHA256
```

```bash
sha256sum -c SHA256SUMS.txt --ignore-missing
```

O valor deve ser igual ao da linha correspondente em `SHA256SUMS.txt`.

## 2. Gravar o cartão (feito por você)

O projeto nunca grava discos físicos automaticamente. Use uma destas opções e
**confira duas vezes qual é o cartão** antes de gravar:

- **Raspberry Pi Imager**: *Choose OS* → *Use custom* → selecione o `.img.xz`
  (não precisa descompactar) → *Choose Storage* → o cartão de 64 GB → *Write*.
  Recuse as "customizações do SO" (não se aplicam ao Pionix OS).
- **balenaEtcher**: *Flash from file* → `.img.xz` → cartão → *Flash*.
- **Linux** (substitua `/dev/sdX` pelo cartão, confirmado com `lsblk`):
  `xzcat PionixOS-0.0.1-Alpha-ARM64.img.xz | sudo dd of=/dev/sdX bs=4M conv=fsync status=progress`

Após gravar, o Windows deve mostrar apenas a unidade `PIONIXBOOT` (FAT32); a
partição EXT4 não é legível no Windows, o que é normal. Não aceite formatar.

## 3. Primeiro boot - o que deve acontecer

| Etapa | Esperado | Tempo aprox. |
|---|---|---|
| Ligar | LED vermelho aceso; LED verde (ACT) piscando (leitura do cartão) | 0-3 s |
| Firmware | Tela preta (o "arco-íris" foi desativado) | 2-5 s |
| Kernel | Texto do log do kernel na HDMI | 5-10 s |
| 1º boot apenas | `Pionix: first boot - expanding root filesystem...` e `expanded to ... MiB` | +5-30 s |
| Pronto | Tela inicial abaixo e prompt `root@pionix:~#` | ~15-40 s |

```
PIONIX OS
Version 0.0.1 Alpha
Architecture: ARM64
Hardware: Raspberry Pi 3 Model B+
System initialized.
```

## 4. Lista de verificação

Digite no teclado USB e anote o resultado de cada item:

1. A tela inicial apareceu na HDMI? (HDMI)
2. O teclado USB digita no prompt? (USB)
3. `pionix-info` mostra `Pionix OS 0.0.1 Alpha`, `ARM64` e `Raspberry Pi 3 Model B Plus`?
4. `df -h /` mostra ~58 GB (raiz expandida para o cartão de 64 GB)?
5. `pionix-diag` termina com `RESULT: N OK, 0 WARN`? Anote qualquer `CHECK WARN`.
6. `reboot` (ou `reiniciar`) reinicia e volta ao prompt?
7. `cat /var/lib/pionix/bootcount` aumentou após o reboot?
8. `Ctrl+Alt+Del` reinicia?
9. `poweroff` (ou `desligar`) encerra: aguarde o LED verde parar de piscar e
   então desligue da tomada (o Pi 3 B+ não corta a própria energia).
10. Opcional: `pionix-keymap br-abnt2` e teste `ç`, acentos e `/`.

## 5. Coletar os logs para o relatório

No Pionix OS:

```
pionix-diag --export
poweroff
```

Coloque o cartão no PC: a pasta `pionix-logs` na unidade `PIONIXBOOT` contém
`boot.log`, `init.log`, `dmesg-boot.log`, `diag-boot.txt`, `diag-export.txt` e
`messages`. Anexe esses arquivos ao relatar o teste (issue no GitHub).

## 6. Problemas comuns

| Sintoma | Causa provável / ação |
|---|---|
| Nada na tela, LED verde não pisca | Cartão mal gravado ou não lido: regrave e confira o SHA-256 |
| LED verde pisca 4 vezes repetidamente | `start.elf` não encontrado: imagem corrompida, regrave |
| LED verde pisca 7 vezes | `Image` (kernel) não encontrado |
| Sem imagem HDMI, mas o LED pisca | Conecte o HDMI **antes** de ligar; teste outro monitor; use o console serial |
| Ícone de raio / `UNDER-VOLTAGE` no `pionix-diag` | Fonte insuficiente: use 5 V / 2,5 A |
| Teclado não responde | Teste outra porta/teclado; `pionix-diag` mostra os dispositivos USB/entrada |
| Para no meio do boot | Use o console serial (115200 8N1, GPIO14=TX, GPIO15=RX, GND) e anote a última linha |

### Console serial

Ligue o adaptador USB-serial 3,3 V (**nunca 5 V**): GND→pino 6, RX do adaptador→
GPIO14/TXD (pino 8), TX do adaptador→GPIO15/RXD (pino 10). Abra a porta COM a
115200 baud (PuTTY, `screen /dev/ttyUSB0 115200`). Login automático também na serial.
