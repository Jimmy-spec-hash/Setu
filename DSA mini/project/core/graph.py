"""Undirected social graph implementation using adjacency lists.

All connection lookups, traversals, and recommendations run in memory
using Python built-in structures and collections.deque (no SQL or external
graph libraries).
"""

import heapq
from collections import deque


class Graph:
    """Undirected simple graph representing accepted student connections.

    Why adjacency list (dict[str, set[str]]):
    - Outer dict maps each username to their connections in O(1) average time.
    - A ``set`` is used per node instead of a ``list`` because:
      1. O(1) average membership check for ``are_connected(a, b)`` (vs O(degree) for a list).
      2. O(1) average edge insertion and removal (vs O(degree) list scan on removal).
      3. Automatic deduplication prevents multi-edges by construction.
      4. Built-in set intersection (``&``) computes ``mutual_connections`` in
         O(min(deg(a), deg(b))) average time.
    - Social graphs are typically sparse (each student connects to a small
      fraction of all students), so adjacency lists use O(V + E) memory rather
      than the O(V^2) required by an adjacency matrix.
    """

    def __init__(self) -> None:
        """Initialize an empty undirected graph.

        Time Complexity: O(1)
        """
        self._adj: dict[str, set[str]] = {}

    def add_user(self, username: str) -> bool:
        """Add a user vertex with an empty neighbour set if not already present.

        Time Complexity: O(1) average
        """
        if username in self._adj:
            return False
        self._adj[username] = set()
        return True

    def remove_user(self, username: str) -> bool:
        """Remove a user and all of their incident edges from the graph.

        Time Complexity: O(deg(username)) average, O(V) worst case
        """
        if username not in self._adj:
            return False

        # Remove this user from every neighbour's set to keep edges symmetric.
        for neighbour in self._adj[username]:
            self._adj[neighbour].discard(username)

        del self._adj[username]
        return True

    def add_edge(self, u: str, v: str) -> bool:
        """Add an undirected connection between u and v.

        Ignores self-edges (u == v), missing users, and duplicate edges so the
        graph remains simple (no self-loops, no multi-edges).

        Time Complexity: O(1) average
        """
        if u == v:
            return False
        if u not in self._adj or v not in self._adj:
            return False
        if v in self._adj[u]:
            return False

        self._adj[u].add(v)
        self._adj[v].add(u)
        return True

    def remove_edge(self, u: str, v: str) -> bool:
        """Remove the undirected connection between u and v if it exists.

        Time Complexity: O(1) average
        """
        if u not in self._adj or v not in self._adj:
            return False
        if v not in self._adj[u]:
            return False

        self._adj[u].remove(v)
        self._adj[v].remove(u)
        return True

    def are_connected(self, u: str, v: str) -> bool:
        """Return True if u and v have a direct connection, False otherwise.

        Time Complexity: O(1) average
        """
        return u in self._adj and v in self._adj[u]

    def neighbours(self, username: str) -> set[str]:
        """Return a copy of the set of direct connections for a user.

        Returns an empty set if the user is not in the graph. Returning a copy
        prevents callers from mutating internal graph state directly.

        Time Complexity: O(deg(username))
        """
        if username not in self._adj:
            return set()
        return set(self._adj[username])

    def degree(self, username: str) -> int:
        """Return the number of direct connections for a user (0 if absent).

        Time Complexity: O(1)
        """
        if username not in self._adj:
            return 0
        return len(self._adj[username])

    def degree_of_connection(self, a: str, b: str) -> int | None:
        """Compute degree of separation between a and b via BFS (1, 2, 3, or None).

        Uses collections.deque for O(1) FIFO pops so nodes are explored level by
        level; stops exploring past depth 3 because farther or unreachable users
        return None.

        Time Complexity: O(V + E) worst case (bounded to 3-hop neighbourhood)
        """
        if a not in self._adj or b not in self._adj or a == b:
            return None

        visited: set[str] = {a}
        queue: deque[tuple[str, int]] = deque([(a, 0)])

        while queue:
            current, dist = queue.popleft()
            if dist >= 3:
                continue

            for neighbour in self._adj[current]:
                if neighbour == b:
                    return dist + 1
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append((neighbour, dist + 1))

        return None

    def shortest_path(self, a: str, b: str) -> list[str]:
        """Find a shortest path of usernames from a to b using BFS.

        Returns [a] when a == b (and present), or an empty list [] when either
        user is missing or b is unreachable from a.

        Time Complexity: O(V + E)
        """
        if a not in self._adj or b not in self._adj:
            return []
        if a == b:
            return [a]

        visited: set[str] = {a}
        parent: dict[str, str | None] = {a: None}
        queue: deque[str] = deque([a])

        while queue:
            current = queue.popleft()
            for neighbour in self._adj[current]:
                if neighbour in visited:
                    continue
                visited.add(neighbour)
                parent[neighbour] = current

                if neighbour == b:
                    # Reconstruct path backwards from b to a, then reverse it.
                    path: list[str] = []
                    node: str | None = b
                    while node is not None:
                        path.append(node)
                        node = parent[node]
                    path.reverse()
                    return path

                queue.append(neighbour)

        return []

    def mutual_connections(self, a: str, b: str) -> set[str]:
        """Return the set of users directly connected to both a and b.

        Time Complexity: O(min(deg(a), deg(b))) average
        """
        if a not in self._adj or b not in self._adj or a == b:
            return set()
        return self._adj[a] & self._adj[b]

    def suggest_people(self, user: str, k: int = 10) -> list[dict]:
        """Suggest up to k non-connected users within 2 hops, ranked by Jaccard score.

        Approach:
        1. Restrict candidates to non-connected users exactly 2 hops away
           (friends-of-friends). Users 1 hop away are already connected, and
           users >= 3 hops away share 0 mutual connections (Jaccard score = 0).
        2. While scanning friends-of-friends, count how many direct friends of
           ``user`` connect to each candidate. Because the graph is undirected,
           this count equals |N(u) ∩ N(v)| without repeated set intersections.
        3. Compute the Jaccard coefficient:
               J(u, v) = |N(u) ∩ N(v)| / |N(u) ∪ N(v)|
           where |N(u) ∪ N(v)| = |N(u)| + |N(v)| - |N(u) ∩ N(v)|.
           Jaccard normalizes by total neighbourhood size so high-degree hubs
           do not dominate solely by having many edges.
        4. Extract the top k candidates using ``heapq.nlargest`` (a size-k
           min-heap under the hood), breaking Jaccard ties by ``mutual_count``.
           Using a heap takes O(C log k) time instead of O(C log C) full sort.

        Returns a list of dicts:
            [{"username": str, "score": float, "mutual_count": int}, ...]

        Time Complexity: O(sum_{v in N(u)} deg(v) + C log k), where C is the
            number of unique 2-hop non-connected candidates.
        """
        if user not in self._adj or k <= 0:
            return []

        direct_friends = self._adj[user]
        if not direct_friends:
            return []

        # Count mutual connections for every non-connected 2-hop candidate.
        mutual_counts: dict[str, int] = {}
        for friend in direct_friends:
            for candidate in self._adj[friend]:
                if candidate == user or candidate in direct_friends:
                    continue
                mutual_counts[candidate] = mutual_counts.get(candidate, 0) + 1

        if not mutual_counts:
            return []

        user_deg = len(direct_friends)
        scored_candidates: list[dict] = []
        for candidate, mutual_count in mutual_counts.items():
            union_size = user_deg + len(self._adj[candidate]) - mutual_count
            jaccard = mutual_count / union_size
            scored_candidates.append(
                {
                    "username": candidate,
                    "score": jaccard,
                    "mutual_count": mutual_count,
                }
            )

        # Rank primarily by Jaccard score, with mutual_count as tie-breaker.
        return heapq.nlargest(
            k,
            scored_candidates,
            key=lambda item: (item["score"], item["mutual_count"]),
        )

    def communities(self, min_size: int = 1) -> list[list[str]]:
        """Discover closely connected student communities via BFS connected components.

        Approach:
        - Each connected component in the undirected graph represents a
          community where every student can reach every other student through
          accepted connections.
        - Runs BFS with ``collections.deque`` from each unvisited vertex to
          group reachable users without recursion-depth limits.
        - Sorts usernames inside each community alphabetically and orders
          communities largest-first (breaking ties alphabetically).

        Time Complexity: O(V + E + V log V)
        """
        visited: set[str] = set()
        components: list[list[str]] = []

        for start in sorted(self._adj):
            if start in visited:
                continue

            component: list[str] = []
            visited.add(start)
            queue: deque[str] = deque([start])

            while queue:
                current = queue.popleft()
                component.append(current)
                for neighbour in self._adj[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)

            if len(component) >= min_size:
                component.sort()
                components.append(component)

        components.sort(key=lambda c: (-len(c), c[0]))
        return components
