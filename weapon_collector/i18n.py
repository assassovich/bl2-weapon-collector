"""Local strings only; locale never participates in saved IDs or settings."""
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from configparser import ConfigParser, Error as ConfigError
import sys
import json
import re
from .wishlist_text import strings as wishlist_strings
from .accessory_text import strings as accessory_strings
from .public_text import strings as public_strings

LOCALES = ('en', 'fr', 'de', 'it', 'es', 'ja', 'ko', 'zh-Hant', 'ru')
ALIASES = {
    'int':'en','eng':'en','english':'en','fra':'fr','fre':'fr','french':'fr',
    'deu':'de','ger':'de','german':'de','ita':'it','italian':'it',
    'esn':'es','esp':'es','spa':'es','spanish':'es','jpn':'ja','jp':'ja','japanese':'ja',
    'kor':'ko','korean':'ko','rus':'ru','russian':'ru','twn':'zh-Hant','cht':'zh-Hant',
    'zh-tw':'zh-Hant','zh-hk':'zh-Hant','zh-hant':'zh-Hant','tchinese':'zh-Hant',
    **{x:x for x in LOCALES if x!='zh-Hant'},
}
_locale='en'


def language():
    return _locale


def set_language(native):
    global _locale
    code=str(native or '').strip().casefold().replace('_','-')
    _locale=ALIASES.get(code,ALIASES.get(code.split('-',1)[0],'en'))
    return _locale


def use_game_language(read):
    return set_language(read())


def ue_language(sdk, get_pc=None):
    """Use UE3's effective interface language, not OS/Steam client language."""
    def read(obj):
        if obj is not None:
            try:
                value=str(obj.GetLanguage()).strip()
                if re.fullmatch(r'[A-Za-z0-9_-]+',value) and value.lower()!='none':
                    return value
            except (AttributeError,RuntimeError,ValueError,TypeError):
                pass
        return None
    try:
        obj=sdk.find_object('Object','Core.Default__Object')
    except (AttributeError,RuntimeError,ValueError,TypeError):
        obj=None
    if value:=read(obj):
        return value
    if get_pc:
        try:
            return read(get_pc(possibly_loading=True))
        except (AttributeError,RuntimeError,ValueError,TypeError):
            pass
    return None


@lru_cache(maxsize=len(LOCALES))
def catalog(locale):
    # importlib.resources supports both an unpacked mod and .sdkmod/zipimport.
    base = json.loads(files(__package__).joinpath('locales',f'{locale}.json').read_text(encoding='utf-8'))
    return {**base, **wishlist_strings(locale), **accessory_strings(locale), **public_strings(locale)}


def tr(message_id, /, **params):
    src=catalog(_locale)
    text=src[message_id] if message_id in src else catalog('en')[message_id]
    return text.format(**params) if params else text


@lru_cache(maxsize=3)
def _local_font_config(code):
    root=Path(sys.executable).parent.parent.parent/'WillowGame'/'Localization'/code
    for path in (root/f'GFxUI.{code}',root/f'GFxUI.{code.lower()}'):
        try:
            data=path.read_bytes()
            return data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
        except (OSError, UnicodeError):
            pass
    return ''


def ui_font(config=None):
    native={'ja':'JPN','ko':'KOR','zh-Hant':'TWN'}.get(_locale)
    if native is None:
        return 'WillowBody'
    parser=ConfigParser(interpolation=None,strict=False)
    try:
        parser.read_string(_local_font_config(native) if config is None else config)
        font=parser.get('Fonts','WillowBody',fallback='').split(',',1)[0].strip()
    except ConfigError:
        font=''
    return font or ('DFGGothicP-W5' if native=='JPN' else '_sans')
