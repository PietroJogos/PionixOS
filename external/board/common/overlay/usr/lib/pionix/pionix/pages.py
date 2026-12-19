# SPDX-License-Identifier: MIT
"""Settings pages index, shared by Pionix Settings and the shell search."""

# (page id, title in pt_BR (translated at runtime), ui icon, search keywords pt/en)
PAGES = [
    ("sistema", "Sistema", "system",
     "sistema hardware cpu processador memória ram armazenamento disco temperatura "
     "system processor memory storage temperature uptime kernel"),
    ("tela", "Tela", "display",
     "tela monitor resolução taxa atualização escala hdmi display resolution refresh scale"),
    ("personalizacao", "Personalização", "palette",
     "personalização tema escuro claro papel de parede cor destaque barra de tarefas relógio "
     "personalization theme dark light wallpaper accent colour taskbar clock"),
    ("dispositivos", "Dispositivos", "devices",
     "dispositivos mouse teclado usb ponteiro layout abnt devices keyboard pointer"),
    ("audio", "Áudio", "audio",
     "áudio som volume saída mudo fone hdmi audio sound output mute speaker"),
    ("rede", "Rede", "network",
     "rede wi-fi wifi ethernet cabo ip endereço bluetooth internet network address"),
    ("idioma", "Idioma e região", "language",
     "idioma região português inglês teclado data hora fuso horário language region "
     "english keyboard date time timezone ntp"),
    ("energia", "Energia", "energy",
     "energia desligar reiniciar desempenho cpu tela inatividade power shutdown restart "
     "performance governor blank"),
    ("sobre", "Sobre", "about",
     "sobre versão pionix licenças about version licenses"),
]


def match(query, translate=lambda s: s):
    q = query.lower().strip()
    if not q:
        return []
    out = []
    for pid, title, icon, kw in PAGES:
        hay = f"{title} {translate(title)} {kw}".lower()
        if all(w in hay for w in q.split()):
            out.append((pid, translate(title), icon))
    return out
