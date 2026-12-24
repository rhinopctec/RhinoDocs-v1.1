"""Which language to use, and Spanish text for what the server writes: letters, checklists, alerts and the handbook."""
import json
import os
import re
from functools import lru_cache

from . import spanish
from .core import get_setting

LANGUAGES = ("en", "es")
COOKIE = "rd-lang"  # one person's choice for their own screens
_env = os.getenv("RHINODOCS_LANGUAGE", "").strip().lower()[:2]


def current(db):
    """The default language: chosen under Administration, or RHINODOCS_LANGUAGE until then."""
    saved = get_setting(db, "language")
    return saved if saved in LANGUAGES else _env if _env in LANGUAGES else "en"


def for_page(request, db):
    own = request.cookies.get(COOKIE)
    return own if own in LANGUAGES else current(db)


def word(lang, text, *values):
    text = spanish.WORDS.get(text, text) if lang == "es" else text
    return text.format(*values) if values else text


def day(lang, d):
    return f"{d.day} de {spanish.MONTHS[d.month - 1]} de {d.year}" if lang == "es" else f"{d:%B} {d.day}, {d.year}"


@lru_cache
def _section(name):
    """One list from static/lang/es.js, so each translation is written only once."""
    with open(os.path.join(os.path.dirname(__file__), "static", "lang", "es.js"), encoding="utf-8") as f:
        body = f.read().split(f"\n  {name}: {{\n", 1)[1].split("\n  },", 1)[0]
    return json.loads("{" + body.strip().rstrip(",") + "}")


def field(lang, label):
    """An asset type or field name."""
    return _section("fields").get(label, label) if lang == "es" else label


def message(lang, text):
    """An error or status text that can contain names and numbers."""
    if lang != "es" or not text:
        return text
    for source, target in _section("server").items():
        pattern = re.sub(r"\\\{\d(\\?#)?\\\}", lambda m: r"([\d-]+)" if m.group(1) else "(.*?)", re.escape(source))
        m = re.fullmatch(pattern, text, re.S)
        if m:
            return re.sub(r"\{(\d)L?\}", lambda x: m.group(int(x.group(1)) + 1), target)
    return text
