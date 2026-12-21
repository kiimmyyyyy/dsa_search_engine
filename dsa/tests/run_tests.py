#!/usr/bin/env python3
"""Automated tests + benchmark.

    python tests/run_tests.py                 unit tests (tests/fixtures) + benchmark
    python tests/run_tests.py --docs DIR      benchmark a different folder (e.g. dataset/docs)
    python tests/run_tests.py --no-bench      unit tests only

NOTE: dataset/STANDARD_TEST_CASES.md is not parsed here because its format is not known.
Add its cases to StandardCases below (query -> expected top document) once you have it.
"""
import argparse
import importlib
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

from src.autocorrect import Autocorrect, edit_distance  # noqa: E402
from src.engine import SearchEngine  # noqa: E402
from src.indexer import InvertedIndex  # noqa: E402
from src.tokenizer import tokenize  # noqa: E402
from src.trie import Trie  # noqa: E402


class TokenizerTests(unittest.TestCase):
    def test_lowercase_punctuation_apostrophes(self):
        self.assertEqual(tokenize("Neural-Networks! Don't PANIC."), ["neural", "networks", "dont", "panic"])

    def test_stopwords(self):
        self.assertEqual(tokenize("the cat is on the mat"), ["cat", "mat"])
        self.assertEqual(tokenize("the cat", remove_stopwords=False), ["the", "cat"])

    def test_empty_and_symbols(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("?!... --"), [])


class TrieTests(unittest.TestCase):
    def setUp(self):
        self.t = Trie()
        for w, f in [("car", 5), ("card", 9), ("care", 9), ("cat", 2), ("dog", 7)]:
            self.t.insert(w, f)

    def test_contains(self):
        self.assertTrue(self.t.contains("card"))
        self.assertFalse(self.t.contains("ca"))          # a prefix is not a word
        self.assertFalse(self.t.contains("cards"))

    def test_suggest_ranked_by_frequency_then_alphabet(self):
        self.assertEqual(self.t.suggest("ca"), ["card", "care", "car", "cat"])
        self.assertEqual(self.t.suggest("ca", top_k=2), ["card", "care"])

    def test_suggest_edge_cases(self):
        self.assertEqual(self.t.suggest("zzz"), [])
        self.assertEqual(self.t.suggest(""), [])
        self.assertEqual(self.t.suggest("dog"), ["dog"])

    def test_insert_accumulates_frequency(self):
        self.t.insert("cat", 20)
        self.assertEqual(self.t.suggest("ca")[0], "cat")
        self.assertEqual(self.t.size, 5)


class EditDistanceTests(unittest.TestCase):
    def test_known_distances(self):
        self.assertEqual(edit_distance("kitten", "sitting"), 3)
        self.assertEqual(edit_distance("", "abc"), 3)
        self.assertEqual(edit_distance("same", "same"), 0)
        self.assertEqual(edit_distance("flaw", "lawn"), 2)

    def test_transposition_option(self):
        self.assertEqual(edit_distance("teh", "the"), 1)
        self.assertEqual(edit_distance("teh", "the", transpositions=False), 2)

    def test_symmetry(self):
        self.assertEqual(edit_distance("algorithm", "algoritm"), edit_distance("algoritm", "algorithm"))


class AutocorrectTests(unittest.TestCase):
    def setUp(self):
        self.ac = Autocorrect({"learning": 10, "learn": 3, "lean": 8, "network": 6, "networks": 4})

    def test_corrects_typos(self):
        self.assertEqual(self.ac.suggest("lerning")[0], "learning")
        self.assertEqual(self.ac.suggest("netwrok")[0], "network")

    def test_known_word_not_corrected(self):
        self.assertEqual(self.ac.suggest("learning"), [])

    def test_frequency_breaks_distance_ties(self):
        ac = Autocorrect({"lean": 8, "leap": 3, "leaf": 1})
        # "leak" is 1 edit from lean, leap and leaf: the most frequent word must come first
        self.assertEqual(ac.suggest("leak", max_results=3), ["lean", "leap", "leaf"])
        # but a closer word always beats a more frequent one
        ac = Autocorrect({"cart": 1, "carton": 99})
        self.assertEqual(ac.suggest("carr")[0], "cart")

    def test_too_far_returns_nothing(self):
        self.assertEqual(self.ac.suggest("qzxvwk"), [])

    def test_numbers_untouched(self):
        self.assertEqual(self.ac.suggest("2024"), [])


class IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = InvertedIndex().build(FIXTURES)

    def names(self, terms, **kw):
        return [self.idx.docs[d].name for d, _, _ in self.idx.search(terms, **kw)]

    def test_loads_all_files_sorted(self):
        self.assertEqual(len(self.idx.docs), 7)
        self.assertEqual([d.name for d in self.idx.docs], sorted(d.name for d in self.idx.docs))

    def test_inverted_index_structure(self):
        postings = self.idx.index["backpropagation"]
        self.assertEqual(len(postings), 1)
        self.assertEqual(list(postings.values()), [1])

    def test_rare_term_finds_its_document(self):
        self.assertEqual(self.names(["backpropagation"]), ["neural_networks.txt"])

    def test_idf_rare_beats_common(self):
        self.assertGreater(self.idx.idf("backpropagation"), self.idx.idf("learning"))
        self.assertGreater(self.idx.idf("learning"), 0)

    def test_or_vs_and(self):
        or_hits = self.names(["gradient", "satellite"], mode="or")
        and_hits = self.names(["gradient", "satellite"], mode="and")
        self.assertEqual(set(or_hits), {"neural_networks.txt", "space_exploration.txt"})
        self.assertEqual(and_hits, [])

    def test_more_matching_terms_rank_higher(self):
        hits = self.names(["machine", "learning"])
        self.assertEqual(hits[0], "machine_learning_basics.txt")

    def test_top_k_limit_and_order(self):
        res = self.idx.search(["learning", "network", "data"], k=2)
        self.assertEqual(len(res), 2)
        self.assertGreaterEqual(res[0][1], res[1][1])
        full = self.idx.search(["learning", "network", "data"], k=50)
        self.assertEqual([r[0] for r in res], [r[0] for r in full[:2]])

    def test_unknown_terms(self):
        self.assertEqual(self.idx.search(["zzzz"]), [])
        self.assertEqual(self.idx.search([]), [])

    def test_deterministic(self):
        a = self.idx.search(["learning", "data"])
        self.assertEqual(a, self.idx.search(["learning", "data"]))

    def test_snippet_contains_term(self):
        snip = self.idx.snippet(self.idx.search(["backpropagation"])[0][0], ["backpropagation"])
        self.assertIn("backpropagation", snip.lower())

    def test_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            InvertedIndex().build("/no/such/folder")


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eng = SearchEngine(FIXTURES)

    def test_basic_search(self):
        r = self.eng.search("neural networks")
        self.assertEqual(r.results[0].name, "neural_networks.txt")
        self.assertIsNone(r.suggestion)

    def test_stopwords_ignored(self):
        self.assertEqual(self.eng.search("the neural networks").terms, ["neural", "networks"])

    def test_did_you_mean(self):
        r = self.eng.search("nueral netwroks", autocorrect=False)
        self.assertEqual((r.total, r.suggestion), (0, "neural networks"))
        # "netwroks" -> "networks" is one swap; "network" would need two edits, so it must not win
        self.assertEqual(r.corrections, {"nueral": "neural", "netwroks": "networks"})
        self.assertEqual(self.eng.search(r.suggestion).results[0].name, "neural_networks.txt")
        auto = self.eng.search("nueral netwroks")                 # default: searched as corrected
        self.assertEqual(auto.showing_for, "neural networks")
        self.assertEqual(auto.results[0].name, "neural_networks.txt")

    def test_suggestion_preserves_user_text(self):
        r = self.eng.search("The Algoritm!", autocorrect=False)
        self.assertEqual(r.suggestion, "The algorithm!")
        self.assertEqual(self.eng.search("The Algoritm!").showing_for, "The algorithm!")

    def test_partly_misspelled_still_returns_hits(self):
        r = self.eng.search("gradient descnet")
        self.assertEqual(r.results[0].name, "neural_networks.txt")
        self.assertEqual(r.suggestion, "gradient descent")

    def test_gibberish(self):
        r = self.eng.search("qzxvwk")
        self.assertEqual((r.total, r.suggestion, r.unknown), (0, None, ["qzxvwk"]))

    def test_auto_correct_when_typed_query_finds_nothing(self):
        r = self.eng.search("lerning machin")
        self.assertEqual((r.showing_for, r.original), ("learning machine", "lerning machin"))
        self.assertGreater(r.total, 0)
        self.assertEqual(r.results[0].name, "machine_learning_basics.txt")

    def test_search_instead_turns_auto_correct_off(self):
        r = self.eng.search("lerning machin", autocorrect=False)
        self.assertEqual((r.total, r.showing_for), (0, None))
        self.assertEqual(r.suggestion, "learning machine")       # still offered as "Did you mean"

    def test_no_auto_correct_when_typed_query_already_matches(self):
        r = self.eng.search("gradient descnet")                   # "gradient" matches on its own
        self.assertIsNone(r.showing_for)
        self.assertEqual(r.suggestion, "gradient descent")

    def test_titles(self):
        r = self.eng.search("neural networks")
        self.assertEqual(r.results[0].title, "Introduction to Neural Networks")
        self.assertEqual(self.eng.search("python").results[0].title, "Python Programming Guide")

    def test_snippet_is_plain_and_not_the_title_line(self):
        for q in ("machine learning", "supervised", "python"):
            for res in self.eng.search(q).results:
                self.assertNotIn("**", res.snippet)
                self.assertFalse(res.snippet.startswith(("#", "-", "*")), res.snippet)
                self.assertNotEqual(res.snippet, res.title)

    def test_empty_queries(self):
        for q in ("", "   ", "???"):
            self.assertEqual(self.eng.search(q).total, 0)

    def test_only_stopwords(self):
        self.assertEqual(self.eng.search("the of and").total, 0)

    def test_autocomplete(self):
        self.assertEqual(self.eng.suggest("neur")[0], "neural")
        self.assertIn("neurons", self.eng.suggest("neur"))
        self.assertTrue(all(s.startswith("deep ") for s in self.eng.suggest("deep lear")))
        self.assertIn("deep learning", self.eng.suggest("deep lear"))

    def test_autocomplete_edge_cases(self):
        self.assertEqual(self.eng.suggest(""), [])
        self.assertEqual(self.eng.suggest("neural "), [])
        self.assertEqual(self.eng.suggest("zzzz"), [])


class FakeVar:
    """Stands in for tk.StringVar (a MagicMock would be shared by every variable)."""
    def __init__(self, value=""):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class GuiSmokeTests(unittest.TestCase):
    """tkinter needs a display, so drive src/gui.py against a fake tkinter whose widgets are
    separate mocks. This catches wiring mistakes in OUR code (wrong method names, events not
    connected, wrong text/banners/pagination). It does NOT prove how the window looks - the
    tkinter option names were checked separately with pyright against the tkinter type stubs,
    and the real window must still be opened once with `python main.py`."""

    WIDGETS = ("Frame", "Label", "Entry", "Button", "Listbox", "Text", "Radiobutton",
               "Scrollbar", "Toplevel")

    def make_app(self, docs=FIXTURES):
        self.tk = mock.MagicMock()
        for name in self.WIDGETS:                         # every widget is its own mock
            getattr(self.tk, name).side_effect = lambda *a, **k: mock.MagicMock()
        self.tk.StringVar = FakeVar
        patcher = mock.patch.dict(sys.modules, {"tkinter": self.tk})
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("src.gui", None)
        self.addCleanup(sys.modules.pop, "src.gui", None)
        self.gui = importlib.import_module("src.gui")
        self.eng = SearchEngine(docs)
        self.app = self.gui.SearchApp(mock.MagicMock(), self.eng)
        return self.app

    def setUp(self):
        self.make_app()

    # -- helpers
    def label_texts(self):
        return [c.kwargs.get("text") for c in self.tk.Label.call_args_list]

    def inserted(self):
        return [(c.args[1], c.args[2] if len(c.args) > 2 else None)
                for c in self.app.results.insert.call_args_list]

    def tagged(self, tag):
        return [t for t, tags in self.inserted()
                if tags and tag in (tags if isinstance(tags, tuple) else (tags,))]

    def type_text(self, text, key="a"):
        self.app.query.set(text)
        self.app.on_key(SimpleNamespace(keysym=key))

    def search(self, q):
        self.app.query.set(q)
        self.app.do_search()

    # -- home screen / suggestions
    def test_starts_on_home_screen(self):
        self.app.home.grid.assert_called()
        self.assertIs(self.app.active_entry, self.app.home_entry)

    def test_typing_drops_suggestions_over_the_page(self):
        self.type_text("neur")
        shown = [c.args[1].strip() for c in self.app.sug_box.insert.call_args_list]
        self.assertEqual(shown[0], "neural")
        self.assertEqual(self.app.sug_box.place.call_args.kwargs["in_"], self.app.home_box)

    def test_no_matches_hides_dropdown(self):
        self.type_text("zzzz")
        self.app.sug_box.place_forget.assert_called()
        self.assertEqual(self.app.sug_items, [])

    def test_navigation_keys_do_not_requery(self):
        self.app.sug_box.insert.reset_mock()
        self.type_text("neur", key="Down")
        self.app.sug_box.insert.assert_not_called()

    def test_arrow_keys_cycle_through_suggestions_and_back(self):
        self.type_text("neur")
        items = list(self.app.sug_items)
        self.assertGreaterEqual(len(items), 2)
        self.app._move(1)
        self.assertEqual(self.app.query.get(), items[0])
        self.app._move(1)
        self.assertEqual(self.app.query.get(), items[1])
        self.app._move(-1)
        self.app._move(-1)
        self.assertEqual(self.app.query.get(), "neur")            # back to what was typed
        self.app._move(-1)
        self.assertEqual(self.app.query.get(), items[-1])         # wraps to the last one

    def test_escape_restores_typed_text_and_closes(self):
        self.type_text("neur")
        self.app._move(1)
        self.app._escape()
        self.assertEqual(self.app.query.get(), "neur")
        self.assertEqual(self.app.sug_items, [])

    def test_clicking_a_suggestion_searches_it(self):
        self.type_text("neur")
        self.app.sug_box.nearest.return_value = 0
        self.app._pick_suggestion(SimpleNamespace(y=5))
        self.assertEqual(self.app.query.get(), "neural")
        self.assertIsNotNone(self.app.resp)
        self.assertEqual(self.app.resp.query, "neural")

    def test_empty_search_does_nothing(self):
        self.search("   ")
        self.assertIsNone(self.app.resp)

    # -- results page
    def test_search_switches_to_results_page(self):
        self.search("gradient descent")
        self.app.page.grid.assert_called()
        self.assertIs(self.app.active_entry, self.app.top_entry)
        self.assertIn("1 result (", self.app.info.configure.call_args.kwargs["text"])

    def test_result_has_path_title_and_bold_matches(self):
        self.search("gradient descent")
        self.assertEqual(self.tagged("path"), ["fixtures \u203a neural_networks.txt\n"])
        self.assertEqual(self.tagged("title"), ["Introduction to Neural Networks\n"])
        self.assertEqual({t.lower() for t in self.tagged("hit")}, {"gradient", "descent"})

    def test_did_you_mean_banner_and_click(self):
        self.search("gradient descnet")
        texts = self.label_texts()
        self.assertIn("Did you mean: ", texts)
        self.assertIn("gradient descent", texts)
        self.app.apply_suggestion()
        self.assertEqual(self.app.query.get(), "gradient descent")
        self.assertIsNone(self.app.resp.suggestion)

    def test_showing_results_for_banner_and_search_instead(self):
        self.search("lerning machin")
        texts = self.label_texts()
        for want in ("Showing results for ", "learning machine", "Search instead for ", "lerning machin"):
            self.assertIn(want, texts)
        self.assertEqual(self.app.query.get(), "learning machine")        # box shows what was searched
        self.assertTrue(self.app.resp.results)

        self.app.search_instead("lerning machin")
        self.assertEqual(self.app.query.get(), "lerning machin")
        self.assertEqual(self.app.resp.total, 0)
        self.assertTrue(any("did not match any documents" in t for t in self.tagged("msgbig")))

    def test_no_results_message(self):
        self.search("qzxvwk")
        self.assertTrue(any("did not match" in t for t in self.tagged("msgbig")))
        self.assertTrue(any("different keywords" in t for t in self.tagged("msg")))

    def test_clicking_a_title_opens_the_document(self):
        self.search("neural")
        self.app.open_document(self.app.resp.results[0].doc_id, self.app.resp.terms)
        self.tk.Toplevel.assert_called()

    def test_feeling_lucky_opens_top_result_or_falls_back(self):
        self.app.query.set("backpropagation")
        self.app.lucky()
        self.tk.Toplevel.assert_called_once()
        self.app.query.set("qzxvwk")
        self.app.lucky()
        self.assertEqual(self.app.resp.total, 0)                          # fell back to results page

    def test_logo_returns_home_and_clears(self):
        self.search("neural")
        self.app.go_home()
        self.assertEqual(self.app.query.get(), "")
        self.assertIs(self.app.active_entry, self.app.home_entry)

    def test_pagination(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for i in range(25):
                with open(os.path.join(d, f"doc{i:02d}.txt"), "w") as fh:
                    fh.write(f"Topic number {i}\n\nA common topic sentence for document {i}.")
            self.make_app(d)
            self.search("topic")
            self.assertEqual(self.app.resp.total, 25)
            self.assertEqual(len(self.tagged("title")), 10)
            self.assertIn("About 25 results (", self.app.info.configure.call_args.kwargs["text"])
            self.assertIsNotNone(self.app.pager)
            self.app.results.insert.reset_mock()
            self.app.go_page(2)
            self.assertEqual(len(self.tagged("title")), 5)                # 25 = 10 + 10 + 5
            self.app.results.insert.reset_mock()
            self.app.go_page(0)
            self.assertEqual(self.tagged("title")[0], "Topic number 0\n")

    def test_single_page_has_no_pager(self):
        self.search("neural")
        self.assertIsNone(self.app.pager)


def benchmark(docs_dir):
    print("\n" + "=" * 64 + f"\nBENCHMARK on {docs_dir}\n" + "=" * 64)
    runs = []
    for _ in range(5):
        t0 = time.perf_counter()
        eng = SearchEngine(docs_dir)
        runs.append((time.perf_counter() - t0) * 1000)
    print(f"documents indexed            : {eng.num_docs}")
    print(f"unique vocabulary (no stops) : {eng.vocab_size}")
    print(f"index build time             : {min(runs):.1f} ms (best of 5), {sum(runs)/5:.1f} ms avg")

    words = sorted(eng.index.index, key=lambda w: -eng.index.df(w))[:20]
    queries = [" ".join(words[i:i + 2]) for i in range(0, 20, 2)] + words[:5]
    pairs = [(w, w[:-2] + w[-1] + w[-2]) for w in words[:20] if len(w) > 4 and w[-1] != w[-2]][:10]
    typos = [t for _, t in pairs]            # last two letters swapped, e.g. "network" -> "netwokr"
    prefixes = [w[:k] for w in words[:10] for k in (1, 2, 3) if len(w) > k]

    def avg_ms(fn, items, reps=20):
        t0 = time.perf_counter()
        for _ in range(reps):
            for it in items:
                fn(it)
        return (time.perf_counter() - t0) * 1000 / (reps * max(1, len(items)))

    print(f"avg query time ({len(queries):>2} queries)   : {avg_ms(eng.search, queries):.3f} ms")
    print(f"avg autocomplete ({len(prefixes):>2} prefixes) : {avg_ms(eng.suggest, prefixes):.4f} ms")
    print(f"avg autocorrect ({len(typos):>2} typos)      : {avg_ms(lambda t: eng.corrector.suggest(t), typos):.3f} ms")
    ok = sum(1 for w, t in pairs if w in eng.corrector.suggest(t, 3))
    print(f"typo corrected within top 3  : {ok}/{len(typos)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs")
    ap.add_argument("--no-bench", action="store_true")
    args = ap.parse_args()

    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not args.no_bench:
        docs = args.docs
        if not docs:
            default = os.path.join(ROOT, "dataset", "docs")
            has_docs = os.path.isdir(default) and any(n.lower().endswith(".txt") for n in os.listdir(default))
            docs = default if has_docs else FIXTURES
        benchmark(docs)
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
