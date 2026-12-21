## DocSearchEngine

DSA DocSearchEngine is a fast and localized search engine tool that is made for desktops using Python.
It searches and indexes across all given and saved documents. 
In order to have quick access on retrieving documents, this engine begins at startup, with real-time autocomplete, 
suggesting and ranking documents. 



## Project Structure
```text
DSA/
└── dsa-search-engine/
    ├── dataset/
    │   ├── docs/               # Untouched 30 .txt files
    │   └── STANDARD_TEST_CASES.md
    ├── src/
    │   ├── tokenizer.py        # Shared lowercase, punctuation stripping, & stopword removal
    │   ├── indexer.py          # Inverted Index + TF-IDF scoring + Ranking
    │   ├── trie.py             # Trie implementation for live Autocomplete
    │   ├── autocorrect.py      # Levenshtein Distance for "Did you mean?"
    │   └── gui.py              # Tkinter GUI connecting all modules
    ├── tests/
    │   └── run_tests.py        # Automated script verifying STANDARD_TEST_CASES.md
    ├── main.py                 # Entry point that loads dataset/docs/ and launches GUI
    └── README.md               # Setup and run instructions
```

## End-to-End Query Flow
| Stage / Module | Role | Example |
| :--- | :--- | :--- |
| **Tokenizer**<br>(`src/tokenizer.py`) | Cleans inputted text by converting all letters to lowercase and extracting whole alphanumeric words. | **Input:** `'AlGorithm'`<br>**Lowercase:** `'algorithm'` |
| **Trie Prefix**<br>(`src/trie.py`) | Suggests the best-matching words based on prefix traversal. | **Input:** `'alg'`<br>**Traversal:** `a → l → g`<br>**Output:** `['algorithms', 'algorithm', 'algebra']` |
| **Autocorrect**<br>(`src/autocorrect.py`) | Corrects spelling mistakes using Levenshtein edit distance to measure word similarity. | **Input:** `'dijksta'`<br>**Best Match:** `'dijkstra'` (edit distance `1`, inserting `'r'`) |
| **Inverted Index**<br>(`src/indexer.py` & `src/engine.py`) | Retrieves and ranks the best-matching documents for the cleaned query. | Maps cleaned query tokens to relevant documents via TF-IDF scoring. |

## Structures Summary

| Structure | Key | Insert | Role |
| :--- | :--- | :--- | :--- |
| `documents` (`dict`) | `filename -> (title, full_text)` | `O(1)` avg | Acts as the storage for raw snippets and lets the documents load in an instant |
| `inverted_index` (`dict`) | `token -> {filename: term_count}` | `O(1)` avg | Avoids full corpus scans by mapping words directly to files |
| `word_freq` (`dict`) | `token -> corpus_total` | `O(1)` avg | Provides autocomplete suggestions and fixes spellings |
| `TrieNode` (`object`) | `children{}`, `is_end`, `frequency` | `O(L)` word len | Condenses prefixes into single tree paths |
| `scores` (`dict`) | `filename -> float_score` | `O(1)` avg | Totals relevance scores per matching document |

## Group Roles

| Member | Role |
| :--- | :--- |
| Yanga, Princess Faye | Indexing Lead |
| Alvarado, Kimberly | Ranking and Query Lead |
| Briza, Pryllanie Kirsten | Autocomplete and Autocorrect Lead |
| Siate, Shawn Ashley | GUI Developer |
| Umali, Leslie Ann G. | Documentation and Testing Lead |

## Documentation
https://drive.google.com/file/d/1CohGsQe9sp5nw6YkT9If9zyIENH1XVw4/view?usp=sharing
