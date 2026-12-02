"""Alternate spellings for the local catalogue's Russian and original titles."""
from functools import lru_cache
import re


_EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,."
_RU = "ёйцукенгшщзхъфывапролджэячсмитьбю"
_TO_RU = str.maketrans(_EN, _RU)
_TO_EN = str.maketrans(_RU, _EN)
_LATIN = str.maketrans(dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya".split(),
)))


def fold(text):
    return text.strip().casefold().replace("ё", "е")


def romanize(text):
    return text.translate(_LATIN).replace("_", "")


@lru_cache(maxsize=16384)
def title_aliases(titles):
    return tuple(dict.fromkeys(romanize(title) for title in titles if title))


def alternatives(raw):
    text = raw.strip().casefold()
    layout = text.translate(_TO_EN if re.search("[а-яё]", text) else _TO_RU)
    return tuple(dict.fromkeys(filter(None, (fold(layout), romanize(fold(text))))))


def one_edit(a, b):
    """One omitted, extra, substituted or transposed letter."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
    if len(a) < len(b):
        return a[i:] == b[i + 1:]
    return (a[i + 1:] == b[i + 1:] or
            (i + 1 < len(a) and a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]))


@lru_cache(maxsize=16384)
def typo_targets(titles):
    return set(titles) | {word for title in titles for word in title.split() if len(word) >= 4}


def corrected_priority(query, variants, titles):
    aliases = title_aliases(titles)
    if any(term in title for term in variants for title in (*titles, *aliases)) or any(query in t for t in aliases):
        return 4
    if len(query) >= 5 and any(one_edit(query, target) for target in typo_targets(titles)):
        return 5
    return None
