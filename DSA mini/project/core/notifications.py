"""Per-user FIFO notification queues using collections.deque.

Notifications cover connection requests, post likes, and post comments/replies.
"""

from collections import deque
import time


class NotificationManager:
    """Manages per-user notification queues in memory.

    Why collections.deque:
    - Each user has a dedicated ``deque`` storing notifications in arrival order.
    - Appending a new notification to the back takes O(1) time.
    - Consuming/evicting the oldest notification from the front via
      ``popleft()`` takes O(1) time (unlike ``list.pop(0)``, which is O(N)).
    """

    VALID_TYPES = {"request", "like", "comment"}

    def __init__(self, max_per_user: int | None = None) -> None:
        """Initialize per-user notification queues.

        Time Complexity: O(1)
        """
        self._max_per_user = max_per_user
        self._queues: dict[str, deque[dict]] = {}
        self._next_id: int = 1

    def push_notification(
        self,
        recipient: str,
        kind: str,
        actor: str,
        message: str,
        target_id: int | None = None,
        timestamp: float | None = None,
    ) -> dict | None:
        """Enqueue a notification onto ``recipient``'s deque (ignores self-events).

        Time Complexity: O(1)
        """
        if kind not in self.VALID_TYPES:
            raise ValueError(f"Unsupported notification type: {kind}")
        if not recipient or recipient == actor:
            return None

        note = {
            "id": self._next_id,
            "type": kind,
            "actor": actor,
            "message": message,
            "target_id": target_id,
            "timestamp": time.time() if timestamp is None else float(timestamp),
            "read": False,
        }
        self._next_id += 1

        q = self._queues.get(recipient)
        if q is None:
            q = deque(maxlen=self._max_per_user)
            self._queues[recipient] = q
        q.append(note)
        return dict(note)

    def notify_request(self, receiver: str, sender: str) -> dict | None:
        """Enqueue a connection-request notification for ``receiver``."""
        return self.push_notification(
            recipient=receiver,
            kind="request",
            actor=sender,
            message=f"{sender} sent you a connection request.",
        )

    def notify_like(self, post_author: str, liker: str, post_id: int) -> dict | None:
        """Enqueue a post-like notification for ``post_author``."""
        return self.push_notification(
            recipient=post_author,
            kind="like",
            actor=liker,
            message=f"{liker} liked your post #{post_id}.",
            target_id=post_id,
        )

    def notify_comment(
        self, post_author: str, commenter: str, post_id: int
    ) -> dict | None:
        """Enqueue a post-comment notification for ``post_author``."""
        return self.push_notification(
            recipient=post_author,
            kind="comment",
            actor=commenter,
            message=f"{commenter} commented on your post #{post_id}.",
            target_id=post_id,
        )

    def pop_notification(self, user: str) -> dict | None:
        """Pop and return the oldest notification from ``user``'s FIFO queue.

        Time Complexity: O(1)
        """
        q = self._queues.get(user)
        if not q:
            return None
        item = q.popleft()
        if not q:
            del self._queues[user]
        return dict(item)

    def peek_notifications(self, user: str, unread_only: bool = False) -> list[dict]:
        """Return a copy of ``user``'s queued notifications in FIFO order.

        Time Complexity: O(N) where N is the user's queued notification count
        """
        q = self._queues.get(user, ())
        if unread_only:
            return [dict(n) for n in q if not n["read"]]
        return [dict(n) for n in q]

    def mark_all_read(self, user: str) -> int:
        """Mark all queued notifications for ``user`` as read; return updated count.

        Time Complexity: O(N) where N is the user's queued notification count
        """
        q = self._queues.get(user)
        if not q:
            return 0
        count = 0
        for n in q:
            if not n["read"]:
                n["read"] = True
                count += 1
        return count

    def unread_count(self, user: str) -> int:
        """Return count of unread notifications in ``user``'s queue.

        Time Complexity: O(N)
        """
        return sum(1 for n in self._queues.get(user, ()) if not n["read"])

    def clear_notifications(self, user: str) -> int:
        """Clear all notifications for ``user`` and return how many were removed.

        Time Complexity: O(1)
        """
        q = self._queues.pop(user, None)
        return len(q) if q is not None else 0
