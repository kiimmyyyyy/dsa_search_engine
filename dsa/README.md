# DSA Search Engine

A document search engine with autocomplete and autocorrect, written in **pure Python 3
(standard library only)**: no external search or spell-check libraries.

## Run

```bash
python main.py                  # GUI, indexes dataset/docs/*.txt
python main.py --docs DIR       # another folder of .txt files
python main.py --cli            # terminal mode (used automatically if tkinter is missing)
python main.py --query "neural networks"
python tests/run_tests.py       # 59 automated tests + benchmark (vocab size, build/query times)
```

Put the shared `.txt` files in `dataset/docs/` (files are found with `sorted(os.listdir(...))`,
nothing is hard-coded). `tkinter` ships with the python.org installers; on Debian/Ubuntu run
`sudo apt install python3-tk`.

## The GUI

- **Home screen**: multicolour logo, centred search box, **Docsearch** and **I'm Feeling Lucky** buttons
  (Lucky opens the top-ranked document directly).
- **Suggestions** drop down over the page as you type; **Up/Down** move through them and put the highlighted
  one in the box, **Esc** puts back what you typed, **Enter** or a click searches.
- **Results page**: slim top bar, "About N results (0.01 seconds)", then for each hit a green path line, a blue
  title (first line of the file), and a snippet with the matching words in **bold**; 10 per page with page numbers.
  Click a title to read the whole document with every match highlighted.
- **Autocorrect banners**: if what you typed finds nothing but a correction does, you get
  *Showing results for **learning machine** / Search instead for lerning machin*. If your words do match
  something but one looks misspelled, you get *Did you mean: **gradient descent***. Both are clickable.
- **Any word / All words** switch above the results (OR / AND matching).

## Layout

```
main.py                 entry point
src/tokenizer.py        ONE shared normaliser: lowercase, alphanumeric tokens, stopwords
src/indexer.py          inverted index, TF-IDF scoring, heap top-k, snippets
src/trie.py             prefix tree for autocomplete
src/autocorrect.py      Levenshtein DP for "Did you mean ...?"
src/engine.py           SearchEngine: ties the four together (GUI and tests talk only to this)
src/gui.py              tkinter front end (no search logic inside)
tests/run_tests.py      unit tests + benchmark;  tests/fixtures/ = 7 small demo documents
dataset/docs/           put the shared .txt files here
```

## Algorithms (for the documentation paper)

| Feature | Structure / algorithm | Complexity | Why this and not the simpler option |
|---|---|---|---|
| Indexing | Hash map `term -> {doc_id: count}` | build O(T) for T tokens; lookup O(1) average | Scanning every file per query is O(total text) |
| Ranking | Cosine-style TF-IDF: `(1+ln c) * idf`, divided by document norm; idf = `ln((1+N)/(1+df))+1` | O(sum of posting lengths) | Raw counts reward long documents and common words |
| Top-k | Size-k binary min-heap (`heapq`) | O(M log k) for M matching docs | Sorting all matches is O(M log M) |
| Autocomplete | Trie with a frequency at each word end | O(L) to reach the prefix, then the subtree | `startswith` over a list is O(V*L) per keystroke |
| Autocorrect | Levenshtein DP table + adjacent swap; candidates limited to length +-d; early exit past the limit; ties broken by frequency | O(C * L^2) | A plain "same letters" match cannot fix insertions/deletions |

Behaviour choices you may need to align with `STANDARD_TEST_CASES.md` (I did not have that file):

- **Stopwords**: removed at index and query time; edit `STOPWORDS` in `src/tokenizer.py`.
- **AND vs OR**: default is OR (more matching terms rank higher); the GUI has an "All words" switch
  (`mode="and"`).
- **Edit-distance threshold**: 1 edit for words up to 4 letters, 2 for longer
  (`Autocorrect.default_max_distance`).
- **Autocorrect policy** (`SearchEngine.search`): the typed query is searched first. Only if it finds nothing
  and the corrected query does, the corrected one is shown with "Showing results for ... / Search instead
  for ..."; otherwise results stay as typed and a "Did you mean" link is added. `autocorrect=False` turns
  the automatic switch off (that is what "Search instead" uses).
- No stemming: `network` and `networks` are different terms.

## Verification status

- Backend (tokenizer, index, ranking, trie, autocorrect, engine): unit-tested; 59 tests passing.
- GUI: **never opened in a real window**, because the machine used to build it has no tkinter. What was checked:
  (1) every widget option and method call in `src/gui.py` against the tkinter type stubs with pyright (0 errors),
  (2) the wiring (suggestions, arrow keys, banners, pagination, Lucky, document window) against a fake tkinter
  in `tests/run_tests.py`. Colours, spacing and fonts are therefore unseen: run `python main.py` once and
  adjust the constants at the top of `src/gui.py` (`BG`, `BLUE_TITLE`, `FONT`, ...) if anything looks off.
  Buttons are native widgets, so on macOS they ignore the grey background colour.
- Measured on the 7 demo documents: build ~1.5 ms, query ~0.2 ms, autocomplete ~0.01 ms, autocorrect ~1.6 ms.
  On a synthetic 40,000-word vocabulary autocorrect takes ~160 ms per misspelled word.
