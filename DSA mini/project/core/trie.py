"""Prefix tree (Trie) implemented from scratch for autocomplete search.

Used to index student usernames and individual words of their display names
so prefix queries run in time proportional to the prefix length rather than
scanning all registered users.
"""


class TrieNode:
    """Single node in the Trie.

    Why dict for children:
    - Maps each character to its child TrieNode in O(1) average time.
    - Uses memory only for branches that actually exist (unlike a fixed-size
      array of 26+ slots per node, which wastes space and cannot handle digits,
      underscores, or Unicode characters cleanly).
    """

    def __init__(self) -> None:
        self.children: dict[str, TrieNode] = {}
        # Stores the target keys (e.g., usernames) associated with words ending here.
        # A set prevents duplicates if the same key is indexed more than once.
        self.items: set[str] = set()


class Trie:
    """Custom Trie supporting insert, delete, and bounded prefix lookup."""

    def __init__(self) -> None:
        """Initialize an empty Trie with a root node.

        Time Complexity: O(1)
        """
        self._root = TrieNode()

    def insert(self, word: str, item: str | None = None) -> None:
        """Insert a lowercased word into the Trie, associating it with item.

        If ``item`` is omitted, the normalized ``word`` itself is stored.

        Time Complexity: O(L) where L is len(word)
        """
        term = word.strip().lower()
        if not term:
            return

        target = term if item is None else item
        node = self._root
        for ch in term:
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
        node.items.add(target)

    def delete(self, word: str, item: str | None = None) -> bool:
        """Remove an association (or entire word) from the Trie, pruning dead nodes.

        If ``item`` is provided, only that item is removed from the terminal
        node's set (leaving other users who share the same word untouched).
        If ``item`` is None, all items at that word's terminal node are cleared.

        Time Complexity: O(L) where L is len(word)
        """
        term = word.strip().lower()
        if not term:
            return False

        # Track the traversed (parent, char) path so unused nodes can be pruned.
        path: list[tuple[TrieNode, str]] = []
        node = self._root
        for ch in term:
            if ch not in node.children:
                return False
            path.append((node, ch))
            node = node.children[ch]

        if item is None:
            if not node.items:
                return False
            node.items.clear()
        else:
            if item not in node.items:
                return False
            node.items.remove(item)

        # Prune empty leaf nodes bottom-up to reclaim memory.
        for parent, ch in reversed(path):
            child = parent.children[ch]
            if not child.items and not child.children:
                del parent.children[ch]
            else:
                break

        return True

    def starts_with(self, prefix: str, limit: int = 10) -> list[str]:
        """Return up to ``limit`` unique indexed items matching ``prefix``.

        Traverses the prefix path in O(P) time, then performs a deterministic
        DFS (sorted child characters) from the prefix node, collecting up to
        ``limit`` unique items without scanning unrelated subtrees.

        Time Complexity: O(P + M) where P is len(prefix) and M is the number
            of nodes visited in the matching subtree before reaching ``limit``.
        """
        if limit <= 0:
            return []

        clean_prefix = prefix.strip().lower()
        node = self._root
        for ch in clean_prefix:
            if ch not in node.children:
                return []
            node = node.children[ch]

        results: list[str] = []
        seen: set[str] = set()
        self._collect(node, results, seen, limit)
        return results

    def _collect(
        self,
        node: TrieNode,
        results: list[str],
        seen: set[str],
        limit: int,
    ) -> None:
        """DFS helper to gather up to ``limit`` unique items in sorted order."""
        if len(results) >= limit:
            return

        for item in sorted(node.items):
            if item not in seen:
                seen.add(item)
                results.append(item)
                if len(results) >= limit:
                    return

        for ch in sorted(node.children):
            self._collect(node.children[ch], results, seen, limit)
            if len(results) >= limit:
                return
