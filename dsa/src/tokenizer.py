"""Shared text normalisation.

Every module (indexer, trie, autocorrect, query handling, GUI highlighting) goes
through this file, so a word is always normalised the same way:

    lowercase -> split into alphanumeric runs -> drop apostrophes -> (optionally) drop stopwords

"Don't" becomes "dont", "Neural-Networks!" becomes ["neural", "networks"].
"""
import re

STOPWORDS = frozenset("""
a about all also am an and any are as at be been being but by can could did do does
for from had has have he her his how i if in into is it its me my no not of on or our
she should so than that the their them then there these they this those to was we were
what when where which who why will with would you your
""".split())

_TOKEN = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")


def scan(text):
    """Yield (token, start, end) for each word; offsets point into the original text."""
    for m in _TOKEN.finditer(text):
        yield m.group().lower().replace("'", "").replace("\u2019", ""), m.start(), m.end()


def tokenize(text, remove_stopwords=True):
    """Return the list of normalised tokens in *text*."""
    return [tok for tok, _, _ in scan(text)
            if not (remove_stopwords and tok in STOPWORDS)]
