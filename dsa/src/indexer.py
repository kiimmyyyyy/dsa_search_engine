"""Inverted index, TF-IDF scoring and heap-based top-k ranking.

Data structures
    index : dict   term -> {doc_id: raw count}        (hash map of hash maps)
    heap  : binary min-heap of size k holding the best documents seen so far

Scoring (cosine-style TF-IDF)
    tf(t, d)   = 1 + ln(count)                  sub-linear: 10 mentions != 10x more relevant
    idf(t)     = ln((1 + N) / (1 + df)) + 1     always > 0, even for words in every document
    w(t, d)    = tf(t, d) * idf(t)
    score(q,d) = sum over query terms of  w(t, d) * idf(t)  /  ||d||
    ||d||      = sqrt(sum over terms in d of w(t, d)^2)      so long documents are not favoured

Complexity
    build   O(total tokens)
    query   O(sum of posting-list lengths of the query terms) + O(M log k) for the heap
            where M is the number of matching documents (never scans documents that do not match)
"""
import heapq
import math
import os

from .tokenizer import scan, tokenize


def derive_title(name, text):
    """First line if it looks like a heading (short, not a sentence), else the file name."""
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    first = first.lstrip("#").strip()
    if 3 <= len(first) <= 90 and not first.endswith((".", ",", ";", ":")):
        return first
    stem = os.path.splitext(name)[0].replace("_", " ").replace("-", " ").strip()
    return stem.title() or name


def _plain_line(line):
    """Strip markdown markers so snippets read as plain text."""
    line = line.strip().lstrip("#>-*+ \t").replace("**", "").replace("`", "")
    return line.strip()


class Document:
    __slots__ = ("name", "path", "text", "length", "title")

    def __init__(self, name, path, text, length):
        self.name, self.path, self.text, self.length = name, path, text, length
        self.title = derive_title(name, text)


class InvertedIndex:
    def __init__(self):
        self.index = {}      # term -> {doc_id: count}
        self.docs = []       # doc_id -> Document
        self._norms = []     # doc_id -> ||d||

    # ------------------------------------------------------------------ build
    def add_document(self, name, text, path=""):
        doc_id = len(self.docs)
        tokens = tokenize(text)
        counts = {}
        for tok in tokens:
            counts[tok] = counts.get(tok, 0) + 1
        for tok, c in counts.items():
            self.index.setdefault(tok, {})[doc_id] = c
        self.docs.append(Document(name, path, text, len(tokens)))
        return doc_id

    def build(self, folder):
        """Index every .txt file in *folder* (sorted, nothing hard-coded)."""
        if not os.path.isdir(folder):
            raise FileNotFoundError(f"document folder not found: {folder}")
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.lower().endswith(".txt") and os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as fh:
                    self.add_document(name, fh.read(), path)
        self._compute_norms()
        return self

    def _compute_norms(self):
        sq = [0.0] * len(self.docs)
        for term, postings in self.index.items():
            idf = self.idf(term)
            for d, c in postings.items():
                sq[d] += ((1 + math.log(c)) * idf) ** 2
        self._norms = [math.sqrt(s) or 1.0 for s in sq]

    # ----------------------------------------------------------------- lookup
    def __contains__(self, term):
        return term in self.index

    def df(self, term):
        return len(self.index.get(term, ()))

    def idf(self, term):
        return math.log((1 + len(self.docs)) / (1 + self.df(term))) + 1

    def vocabulary(self):
        """term -> total number of occurrences in the whole collection."""
        return {t: sum(p.values()) for t, p in self.index.items()}

    # ---------------------------------------------------------------- ranking
    def search(self, terms, k=20, mode="or"):
        """Return up to *k* (doc_id, score, matched_terms) tuples, best first.

        mode="or"  : documents containing at least one known term (more terms rank higher)
        mode="and" : documents containing every term
        """
        terms = list(dict.fromkeys(terms))                 # unique, keep order
        known = [t for t in terms if t in self.index]
        if not known or (mode == "and" and len(known) < len(terms)):
            return []

        scores, matched = {}, {}
        for t in known:
            idf = self.idf(t)
            for d, c in self.index[t].items():
                scores[d] = scores.get(d, 0.0) + (1 + math.log(c)) * idf * idf
                matched.setdefault(d, []).append(t)

        heap = []                                          # min-heap of (score, -doc_id)
        for d, s in scores.items():
            if mode == "and" and len(matched[d]) < len(known):
                continue
            item = (s / self._norms[d], -d)
            if len(heap) < k:
                heapq.heappush(heap, item)
            elif item > heap[0]:
                heapq.heapreplace(heap, item)
        return [(-nd, s, matched[-nd]) for s, nd in sorted(heap, reverse=True)]

    # --------------------------------------------------------------- snippets
    def snippet(self, doc_id, terms, width=220):
        """The line with the most distinct query terms, trimmed around the first hit."""
        wanted = set(terms)
        doc = self.docs[doc_id]
        best_line, best_hits = "", -1
        for line in doc.text.splitlines():
            line = _plain_line(line)
            if not line or line == doc.title:      # the title is already shown above the snippet
                continue
            hits = len({t for t, _, _ in scan(line)} & wanted)
            if hits > best_hits:
                best_line, best_hits = line, hits
        if len(best_line) <= width:
            return best_line
        first = next((s for t, s, _ in scan(best_line) if t in wanted), 0)
        start = max(0, first - width // 3)
        end = min(len(best_line), start + width)
        return ("… " if start else "") + best_line[start:end].strip() + (" …" if end < len(best_line) else "")
