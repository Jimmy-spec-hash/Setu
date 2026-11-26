"""Per-user Undo stack implemented using Python lists as LIFO stacks.

Supports undoing reversible user actions such as deleting a post, removing a
connection, creating a post, and updating a profile.
"""

from core.feed import FeedManager
from core.graph import Graph
from core.user_store import UserStore


class UndoManager:
    """Maintains a LIFO undo stack per user.

    Why a stack (Python list with append/pop):
    - Undo always reverses the *most recently* performed action first
      (Last-In, First-Out).
    - Python's ``list`` implements a dynamic array stack where ``append()``
      (push) and ``pop()`` (pop from top) both run in O(1) amortized time.
    - Storing one stack per username in a ``dict`` isolates each user's undo
      history in O(1) average lookup time.
    """

    def __init__(
        self,
        graph: Graph | None = None,
        feed: FeedManager | None = None,
        user_store: UserStore | None = None,
        max_history: int = 50,
    ) -> None:
        """Initialize per-user undo stacks bound to core structures.

        Time Complexity: O(1)
        """
        self._graph = graph
        self._feed = feed
        self._user_store = user_store
        self._max_history = max_history
        self._stacks: dict[str, list[dict]] = {}

    def push_action(self, username: str, action: str, data: dict) -> None:
        """Push a reversible action record onto ``username``'s LIFO stack.

        Time Complexity: O(1) amortized (O(M) only if trimming past max_history)
        """
        stack = self._stacks.setdefault(username, [])
        stack.append({"action": action, "data": data})
        if self._max_history > 0 and len(stack) > self._max_history:
            stack.pop(0)

    def record_delete_post(self, username: str, post_snapshot: dict) -> None:
        """Record a deleted post snapshot so it can be restored on undo."""
        self.push_action(username, "delete_post", {"snapshot": post_snapshot})

    def record_remove_connection(self, username: str, other_user: str) -> None:
        """Record a removed connection so the undirected edge can be restored."""
        self.push_action(
            username,
            "remove_connection",
            {"user_a": username, "user_b": other_user},
        )

    def record_create_post(self, username: str, post_id: int) -> None:
        """Record a newly created post so undo deletes it."""
        self.push_action(username, "create_post", {"post_id": post_id})

    def record_update_profile(self, username: str, previous_profile: dict) -> None:
        """Record a previous profile snapshot so undo reverts profile fields."""
        self.push_action(username, "update_profile", {"profile": previous_profile})

    def peek(self, username: str) -> dict | None:
        """Return the most recent undoable action without popping it.

        Time Complexity: O(1)
        """
        stack = self._stacks.get(username)
        if not stack:
            return None
        return dict(stack[-1])

    def can_undo(self, username: str) -> bool:
        """Return True if ``username`` has at least one undoable action.

        Time Complexity: O(1)
        """
        return bool(self._stacks.get(username))

    def history_size(self, username: str) -> int:
        """Return the number of actions currently on ``username``'s undo stack.

        Time Complexity: O(1)
        """
        return len(self._stacks.get(username, ()))

    def undo(self, username: str) -> tuple[bool, str]:
        """Pop and reverse ``username``'s most recent action.

        Time Complexity: O(1) stack pop + complexity of the reverse operation
        """
        stack = self._stacks.get(username)
        if not stack:
            return False, "Nothing to undo."

        entry = stack.pop()
        if not stack:
            del self._stacks[username]

        action = entry["action"]
        data = entry["data"]

        if action == "delete_post":
            if self._feed is None:
                return False, "FeedManager is not attached."
            restored = self._feed.restore_post(data["snapshot"])
            return True, f"Restored post #{restored['id']}."

        if action == "remove_connection":
            if self._graph is None:
                return False, "Graph is not attached."
            ok = self._graph.add_edge(data["user_a"], data["user_b"])
            if not ok:
                return False, "Could not restore connection."
            return True, f"Restored connection with {data['user_b']}."

        if action == "create_post":
            if self._feed is None:
                return False, "FeedManager is not attached."
            ok = self._feed.delete_post(data["post_id"], username)
            if not ok:
                return False, "Post could not be removed."
            return True, f"Undid creation of post #{data['post_id']}."

        if action == "update_profile":
            if self._user_store is None:
                return False, "UserStore is not attached."
            prev = data["profile"]
            ok = self._user_store.update_profile(
                username=username,
                name=prev["name"],
                programme=prev["programme"],
                year=prev["year"],
                bio=prev["bio"],
                skills=prev["skills"],
            )
            if not ok:
                return False, "Could not restore profile."
            return True, "Restored previous profile."

        return False, f"Unknown undo action: {action}"
