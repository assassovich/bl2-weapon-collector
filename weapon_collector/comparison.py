"""Read and compare the game's visible item-card rows without keeping SDK wrappers."""
from collections import Counter
from html import unescape
import re


_INLINE_HTML = re.compile(r'</?(?:font|b|i|u|span|img)\b[^>]*>', re.I)
_HTML_BREAK = re.compile(r'<br\s*/?>', re.I)
_SDK_ERRORS = (AttributeError, RuntimeError, TypeError, ValueError)


def show_native_comparison(movie, pc, preview, baseline):
    """Use the stock card's own comparison logic and arrow sprites."""
    if pc is not None and baseline is not None and preview is not None:
        if card := movie.ItemCard:
            card.SetItemCardEx(pc, preview, baseline, 0, 0)


def _plain(text):
    return ' '.join(unescape(_INLINE_HTML.sub('', _HTML_BREAK.sub(' ', text))).split())


def snapshot_card(item, context, movie=None):
    """Use the same TopStatData out array as ItemCardGFxObject.SetItemCardEx."""
    if item is None or context is None:
        return None
    try:
        _, stats = item.GetInventoryStatNumberData([], None, context)
        rows = []
        for index, stat in enumerate(stats):
            label = stat.LabelText
            # The stock card resolves data-store markup on its first label.
            if index == 0 and movie is not None:
                try:
                    label = movie.ResolveDataStoreMarkup(label) or label
                except _SDK_ERRORS:
                    pass
            label = _plain(label)
            value = _plain(' '.join((stat.ValueText, stat.AuxText)))
            if label and any(char.isdecimal() for char in value):
                rows.append((label, value))
    except _SDK_ERRORS:
        return None
    return tuple(rows)


def changed_stats(before, after):
    if before is None or after is None:
        return None
    old, new = dict(before), dict(after)
    old_counts = Counter(label for label, _ in before)
    new_counts = Counter(label for label, _ in after)
    labels = [label for label in old | new if old_counts[label] <= 1 and new_counts[label] <= 1]
    if not labels:
        return None
    return tuple((label, old.get(label), new.get(label)) for label in labels
                 if old.get(label) != new.get(label))


def compare_items(original, preview, context, movie=None):
    """Call synchronously with the live items; return only localized Python text."""
    return changed_stats(snapshot_card(original, context, movie), snapshot_card(preview, context, movie))
