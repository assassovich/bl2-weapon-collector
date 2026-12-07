"""Read localized display strings from the running SDK archive, never IDs."""
from functools import lru_cache
from importlib.resources import files
import json

NATIVE = {'int': 'en', 'eng': 'en', 'rus': 'ru', 'deu': 'de', 'fra': 'fr',
          'ita': 'it', 'esn': 'es', 'jpn': 'ja', 'kor': 'ko', 'twn': 'zh-Hant',
          'zh-tw': 'zh-Hant', 'zh-hk': 'zh-Hant', 'zh-hant': 'zh-Hant'}
LOCALES = frozenset(NATIVE.values())


def locale_for(code):
    value = str(code or '').strip().replace('_', '-').casefold()
    return NATIVE.get(value, value if value in LOCALES else 'en')


@lru_cache(maxsize=len(LOCALES))
def catalog(locale):
    return json.loads(files(__package__).joinpath('locales', f'{locale}.json').read_text(encoding='utf-8'))


def text(key, code='en'):
    locale = locale_for(code)
    value = catalog(locale).get(key)
    return value if value else catalog('en')[key]


def hud_text(value, locale):
    # BL2's native Japanese WillowBody font; other locales already use
    # the appropriate face in the original movie.
    return f'<font face="DFGGothicP-W5">{value}</font>' if locale == 'ja' else value
