## Project Structure

DSA
dsa-search-engine/
├── dataset/
│   ├── docs/                   # Untouched 30 .txt files
│   └── STANDARD_TEST_CASES.md
├── src/
│   ├── tokenizer.py            # Shared lowercase, punctuation stripping, & stopword removal
│   ├── indexer.py              # Inverted Index + TF-IDF scoring + Ranking
│   ├── trie.py                 # Trie implementation for live Autocomplete
│   ├── autocorrect.py          # Levenshtein Distance for "Did you mean?"
│   └── gui.py                  # Tkinter GUI connecting all modules
├── tests/
│   └── run_tests.py            # Automated script verifying STANDARD_TEST_CASES.md
├── main.py                     # Entry point that loads dataset/docs/ and launches GUI
└── README.md                   # Setup and run instructions

##Documentation
https://drive.google.com/file/d/1CohGsQe9sp5nw6YkT9If9zyIENH1XVw4/view?usp=sharing
