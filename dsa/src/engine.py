"""SearchEngine: ties tokenizer + index + trie + autocorrect together.

The GUI (and the tests) only talk to this class, so all the logic can be run and tested
without a window.
"""
import time
from dataclasses import dataclass, field

from .autocorrect import Autocorrect
from .indexer import InvertedIndex
from .tokenizer import scan, tokenize
from .trie import Trie


@dataclass
class Result:
    doc_id: int
    name: str
    score: float
    snippet: str
    matched: list
    title: str = ""


@dataclass
class Response:
    query: str
    terms: list                                       # normalised terms that were searched
    results: list = field(default_factory=list)
    suggestion: str | None = None                            # corrected query text ("Did you mean ...")
    showing_for: str | None = None                           # set when the corrected query was searched instead
    original: str | None = None                              # what the user actually typed in that case
    corrections: dict = field(default_factory=dict)   # {typo: replacement}
    unknown: list = field(default_factory=list)       # terms not in the collection, no fix found
    total: int = 0
    took_ms: float = 0.0


class SearchEngine:
    def __init__(self, docs_dir):
        t0 = time.perf_counter()
        self.index = InvertedIndex().build(docs_dir)
        vocab = self.index.vocabulary()
        self.trie = Trie()
        for word, freq in vocab.items():
            self.trie.insert(word, freq)
        self.corrector = Autocorrect(vocab)
        self.build_ms = (time.perf_counter() - t0) * 1000

    # ------------------------------------------------------------------ stats
    @property
    def num_docs(self):
        return len(self.index.docs)

    @property
    def vocab_size(self):
        return len(self.index.index)

    # ----------------------------------------------------------- autocomplete
    def suggest(self, text, top_k=5):
        """Completions for the word being typed; earlier words are kept as typed."""
        if not text or text[-1].isspace():
            return []
        toks = list(scan(text))
        if not toks:
            return []
        word, start, _ = toks[-1]
        return [text[:start] + w for w in self.trie.suggest(word, top_k)]

    # ----------------------------------------------------------------- search
    def search(self, query, k=20, mode="or", autocorrect=True):
        """Search *query*.

        If nothing matches but every misspelling has a fix and *autocorrect* is on, the corrected
        query is searched instead and the response says so (showing_for / original), like
        "Showing results for ... / Search instead for ...". If the typed query already finds
        documents, they are kept and only a "Did you mean" suggestion is attached.
        """
        resp = self._search_once(query, k, mode)
        if autocorrect and resp.suggestion and resp.total == 0:
            fixed = self._search_once(resp.suggestion, k, mode)
            if fixed.total:
                fixed.showing_for, fixed.original = resp.suggestion, query
                fixed.took_ms += resp.took_ms
                return fixed
        return resp

    def _search_once(self, query, k, mode):
        t0 = time.perf_counter()
        terms = tokenize(query) or tokenize(query, remove_stopwords=False)
        resp = Response(query=query, terms=terms)

        for t in dict.fromkeys(terms):
            if t not in self.index:
                fixes = self.corrector.suggest(t, max_results=1)
                if fixes:
                    resp.corrections[t] = fixes[0]
                else:
                    resp.unknown.append(t)
        if resp.corrections:
            resp.suggestion = self._rewrite(query, resp.corrections)

        hits = self.index.search(terms, k=k, mode=mode)
        resp.total = len(hits)
        for doc_id, score, matched in hits:
            doc = self.index.docs[doc_id]
            resp.results.append(Result(doc_id, doc.name, score,
                                       self.index.snippet(doc_id, matched), matched, doc.title))
        resp.took_ms = (time.perf_counter() - t0) * 1000
        return resp

    @staticmethod
    def _rewrite(query, corrections):
        out, last = [], 0
        for tok, s, e in scan(query):
            out.append(query[last:s])
            out.append(corrections.get(tok, query[s:e]))
            last = e
        out.append(query[last:])
        return "".join(out)
