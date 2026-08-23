"""Uzbek script handling.

Uzbek is written in both Latin (official, dominant among the school-age
audience) and Cyrillic (still common with older users and a lot of legacy
content). Users type search terms in whichever script is on their keyboard,
so every searchable string is stored alongside a script-independent fold key.

`fold()` is deliberately lossy: it strips the tail characters that distinguish
gʻ/g and oʻ/o precisely so that "Oʻzbek", "O'zbek", "Ozbek" and "Ўзбек" all
collapse to the same key.
"""

import re
import unicodedata

# Longest-first: multi-character Latin outputs must be applied before the
# single characters they contain.
_CYRILLIC_TO_LATIN: list[tuple[str, str]] = [
    ("щ", "shch"),
    ("ш", "sh"),
    ("ч", "ch"),
    ("ё", "yo"),
    ("ю", "yu"),
    ("я", "ya"),
    ("ц", "ts"),
    ("ғ", "g'"),
    ("ў", "o'"),
    ("қ", "q"),
    ("ҳ", "h"),
    ("а", "a"),
    ("б", "b"),
    ("в", "v"),
    ("г", "g"),
    ("д", "d"),
    ("е", "e"),
    ("ж", "j"),
    ("з", "z"),
    ("и", "i"),
    ("й", "y"),
    ("к", "k"),
    ("л", "l"),
    ("м", "m"),
    ("н", "n"),
    ("о", "o"),
    ("п", "p"),
    ("р", "r"),
    ("с", "s"),
    ("т", "t"),
    ("у", "u"),
    ("ф", "f"),
    ("х", "x"),
    ("ъ", "'"),
    ("ь", ""),
    ("э", "e"),
    ("ы", "i"),
]

# Every apostrophe-like glyph in circulation: ASCII, typographic, the modifier
# letter turned comma that the official Latin orthography actually specifies,
# and the backtick people substitute for it.
_APOSTROPHES = "'‘’ʻʼʽ`´"

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def cyrillic_to_latin(text: str) -> str:
    """Transliterate Uzbek Cyrillic to Latin, leaving Latin text untouched."""
    out = []
    for ch in text:
        lower = ch.lower()
        replacement = None
        for cyr, lat in _CYRILLIC_TO_LATIN:
            if lower == cyr:
                replacement = lat
                break
        if replacement is None:
            out.append(ch)
        elif ch.isupper() and replacement:
            out.append(replacement[0].upper() + replacement[1:])
        else:
            out.append(replacement)
    return "".join(out)


def fold(text: str) -> str:
    """Script-independent search key.

    Latin, Cyrillic and apostrophe-variant spellings of the same word all
    produce an identical key.
    """
    if not text:
        return ""
    latin = cyrillic_to_latin(text).lower()
    latin = "".join(c for c in latin if c not in _APOSTROPHES)
    # Decompose so that Russian/Latin diacritics collapse to their base letter.
    latin = unicodedata.normalize("NFKD", latin)
    latin = "".join(c for c in latin if not unicodedata.combining(c))
    return _NON_ALNUM.sub(" ", latin).strip()


SUPPORTED_LOCALES = ("uz", "ru")
DEFAULT_LOCALE = "uz"


def normalize_locale(value: str | None) -> str:
    """Map an Accept-Language-ish value onto a locale we actually ship."""
    if not value:
        return DEFAULT_LOCALE
    primary = value.split(",")[0].split("-")[0].strip().lower()
    # uz-Cyrl and uz-Latn are the same content to us; the client picks a script.
    return primary if primary in SUPPORTED_LOCALES else DEFAULT_LOCALE


def pick(locale: str, uz: str, ru: str | None) -> str:
    """Choose a translated string, falling back to Uzbek."""
    if locale == "ru" and ru:
        return ru
    return uz
