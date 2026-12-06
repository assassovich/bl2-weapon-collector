"""Text and language selection; never translate persisted option IDs."""
import json
from functools import lru_cache
from importlib.resources import files

NATIVE = {
    'int': 'en', 'eng': 'en', 'rus': 'ru', 'deu': 'de', 'fra': 'fr',
    'esn': 'es', 'ita': 'it', 'jpn': 'ja', 'kor': 'ko', 'twn': 'zh-Hant',
    'zh-tw': 'zh-Hant', 'zh-hk': 'zh-Hant', 'zh-hant': 'zh-Hant',
}
LANGUAGES = tuple(dict.fromkeys(NATIVE.values()))


def locale_for(code):
    normalized = str(code or '').strip().replace('_', '-').casefold()
    if normalized in NATIVE:
        return NATIVE[normalized]
    return normalized if normalized in LANGUAGES else 'en'


@lru_cache(maxsize=len(LANGUAGES))
def catalog(locale):
    return json.loads(files(__package__).joinpath('locales', f'{locale}.json').read_text(encoding='utf-8'))


def text(key, code=None, /, **values):
    locale = locale_for(code)
    translated = catalog(locale).get(key)
    if translated is None:
        translated = catalog('en')[key]
    return translated.format(**values) if values else translated


def engine_language(sdk, pc=None):
    # The actual UE language is available on the core default object before a pawn exists.
    try:
        core = sdk.find_object('Object', 'Core.Default__Object')
    except (AttributeError, RuntimeError, ValueError, TypeError):
        core = None
    for obj in (pc, core):
        if obj is not None:
            try:
                code = str(obj.GetLanguage()).strip()
                if code and code.casefold() != 'none':
                    return code
            except (AttributeError, RuntimeError, ValueError, TypeError):
                pass
    return 'INT'


def flash(text_value, code):
    # This is BL2's installed Japanese WillowBody mapping. Other built-in
    # locales use the movie's stock font rather than a system font override.
    if locale_for(code) == 'ja':
        return f'<font face="DFGGothicP-W5">{text_value}</font>'
    return text_value
