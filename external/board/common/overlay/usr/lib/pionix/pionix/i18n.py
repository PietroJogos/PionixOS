# SPDX-License-Identifier: MIT
"""Pionix translations. Source strings are Brazilian Portuguese (the default
language); English comes from i18n_en.EN. Dates are formatted here so they do
not depend on the C library's locale data."""

from .i18n_en import EN

DAYS = {"pt_BR": ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
                  "sábado", "domingo"],
        "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
DAYS_SHORT = {"pt_BR": ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"],
              "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}
MONTHS = {"pt_BR": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                    "setembro", "outubro", "novembro", "dezembro"],
          "en": ["January", "February", "March", "April", "May", "June", "July", "August",
                 "September", "October", "November", "December"]}


class Translator:
    def __init__(self, lang="pt_BR"):
        self.lang = "en" if (lang or "").startswith("en") else "pt_BR"

    def gettext(self, text):
        if self.lang == "en":
            return EN.get(text, text)
        return text

    def short_date(self, t):
        if self.lang == "en":
            return f"{t.tm_mon:02d}/{t.tm_mday:02d}/{t.tm_year}"
        return f"{t.tm_mday:02d}/{t.tm_mon:02d}/{t.tm_year}"

    def long_date(self, t):
        day = DAYS[self.lang][t.tm_wday]
        month = MONTHS[self.lang][t.tm_mon - 1]
        if self.lang == "en":
            return f"{day}, {month} {t.tm_mday}, {t.tm_year}"
        return f"{day}, {t.tm_mday} de {month} de {t.tm_year}"
