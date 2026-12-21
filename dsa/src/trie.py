"""Trie (prefix tree) for live autocomplete.

Every vocabulary word is stored character by character; the node that ends a word
remembers how often the word occurs in the collection.

Complexity
    insert(word)           O(L)
    contains(word)         O(L)
    suggest(prefix, k)     O(L) to reach the prefix node, then O(S) to visit the S nodes below it,
                           plus O(W log k) to pick the top k of the W completions found
    (scanning a list with str.startswith costs O(V * L) for V vocabulary words, on every keystroke)
"""
import heapq


class TrieNode:
    __slots__ = ("children", "freq", "is_end")

    def __init__(self):
        self.children = {}
        self.freq = 0
        self.is_end = False


class Trie:
    def __init__(self):
        self.root = TrieNode()
        self.size = 0

    def insert(self, word, freq=1):
        node = self.root
        for ch in word:
            node = node.children.setdefault(ch, TrieNode())
        if not node.is_end:
            node.is_end = True
            self.size += 1
        node.freq += freq

    def _walk(self, prefix):
        node = self.root
        for ch in prefix:
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def contains(self, word):
        node = self._walk(word)
        return bool(node and node.is_end)

    def suggest(self, prefix, top_k=5):
        """Most frequent words starting with *prefix* (ties broken alphabetically)."""
        node = self._walk(prefix)
        if node is None or not prefix:
            return []
        found, stack = [], [(node, prefix)]
        while stack:                                   # iterative DFS: no recursion limit issues
            cur, word = stack.pop()
            if cur.is_end:
                found.append((cur.freq, word))
            for ch, child in cur.children.items():
                stack.append((child, word + ch))
        return [w for _, w in heapq.nsmallest(top_k, found, key=lambda fw: (-fw[0], fw[1]))]
