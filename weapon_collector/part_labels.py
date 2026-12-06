"""Presentation-only part captions, cached independently by UI language."""
from functools import lru_cache
from importlib.resources import files
import json


def _read(locale):
    return json.loads(files(__package__).joinpath('part_labels', locale + '.json').read_text(encoding='utf-8'))


@lru_cache(maxsize=2)
def _labels(locale):
    try:
        data = _read(locale)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def lookup(path, locale):
    if path:
        text = _labels(locale).get(path)
        if isinstance(text, str) and text:
            return text
    return None
