"""Autocorrect ("Did you mean ...?") using Levenshtein edit distance.

edit_distance(a, b) is the classic dynamic-programming table: cell [i][j] holds the cheapest way
to turn a[:i] into b[:j] using insertions, deletions and substitutions (cost 1 each).
We also allow swapping two adjacent letters (cost 1) so the very common typo "teh" -> "the"
or "recieve" -> "receive" counts as one edit instead of two. Pass transpositions=False for
plain Levenshtein.

Complexity
    edit_distance          O(len(a) * len(b)) time, O(len(a) * len(b)) space
    Autocorrect.suggest    only words whose length differs by <= max_dist are compared, so the
                           cost is O(C * L^2) for the C candidates of a similar length
"""


def edit_distance(a, b, transpositions=True, limit=None):
    """Edit distance between a and b. With *limit*, gives up early and returns limit + 1
    as soon as every cell of a row exceeds it (the final answer can only be larger)."""
    la, lb = len(a), len(b)
    dp = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        dp[i][0] = i
    for j in range(lb + 1):
        dp[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1,          # deletion
                           dp[i][j - 1] + 1,          # insertion
                           dp[i - 1][j - 1] + cost)   # substitution / match
            if (transpositions and i > 1 and j > 1
                    and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]):
                dp[i][j] = min(dp[i][j], dp[i - 2][j - 2] + 1)
        if limit is not None and min(dp[i]) > limit:
            return limit + 1
    return dp[la][lb]


class Autocorrect:
    def __init__(self, vocab_freq):
        """vocab_freq: {word: how often it occurs in the collection}"""
        self.freq = vocab_freq
        self.by_length = {}
        for w in vocab_freq:
            self.by_length.setdefault(len(w), []).append(w)

    @staticmethod
    def default_max_distance(word):
        return 1 if len(word) <= 4 else 2       # short words: 2 edits would match almost anything

    def suggest(self, word, max_results=3, max_dist=None):
        """Closest vocabulary words, best first: smaller distance wins, then higher frequency."""
        if word in self.freq or word.isdigit() or not word:
            return []
        md = self.default_max_distance(word) if max_dist is None else max_dist
        scored = []
        for length in range(len(word) - md, len(word) + md + 1):
            for cand in self.by_length.get(length, ()):
                d = edit_distance(word, cand, limit=md)
                if d <= md:
                    scored.append((d, -self.freq[cand], cand))
        scored.sort()
        return [c for _, _, c in scored[:max_results]]
